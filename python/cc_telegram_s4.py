"""Telegram S4: daftar penerima lokal dan notifikasi peristiwa terstruktur."""
import json
import os
import queue
import re
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid

_TOKEN = re.compile(r'^\d{5,15}:[A-Za-z0-9_-]{25,100}$')
_TOKEN_IN_TEXT = re.compile(r'\d{5,15}:[A-Za-z0-9_-]{25,100}')
_CHAT = re.compile(r'^-?\d{1,20}$')

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

_OPENER = urllib.request.build_opener(_NoRedirect())

def _send(token, chat_id, text):
    url = 'https://api.telegram.org/bot' + token + '/sendMessage'
    data = urllib.parse.urlencode({'chat_id': chat_id, 'text': text}).encode()
    request = urllib.request.Request(url, data=data, method='POST')
    try:
        with _OPENER.open(request, timeout=8) as r:
            return json.loads(r.read(65536).decode('utf-8')).get('ok') is True
    except Exception:
        return False  # Pesan error jaringan bisa berisi token.


def _value(value):
    if value is None or value == '':
        return '—'
    text = str(value).replace('\r', ' ').replace('\n', ' ')[:200]
    text = re.sub(r'\b\d{5,15}:[A-Za-z0-9_-]{25,100}\b', '[TOKEN DIHAPUS]', text)
    return re.sub(r'(?i)(password|token|secret)\s*[=:]\s*\S+', r'\1=[DIHAPUS]', text)


def format_event(kind, account, order, portfolio=None, timestamp=None):
    """Hanya event trading eksplisit, tidak merangkai log bebas engine."""
    if kind not in ('entry', 'blocked', 'closed'):
        raise ValueError('jenis peristiwa tidak dikenal')
    account = account if isinstance(account, dict) else {}
    order = order if isinstance(order, dict) else {}
    portfolio = portfolio if isinstance(portfolio, dict) else {}
    titles = {'entry': 'ENTRY BERHASIL', 'blocked': 'ENTRY GAGAL / TERHALANG FILTER', 'closed': 'ORDER TERTUTUP'}
    lines = ['RBT FX S4 — ' + titles[kind], '', 'DETAIL AKUN',
             'NAMA AKUN : ' + _value(account.get('name')),
             'SERVER AKUN : ' + _value(account.get('server')),
             'JENIS AKUN : ' + _value(account.get('kind')),
             'SALDO : ' + _value(account.get('balance')), '',
             'DETAIL SETELAH ORDER TRANSAKSI' if kind == 'closed' else 'DETAIL SEBELUM ORDER TRANSAKSI',
             'NAMA PAIR : ' + _value(order.get('symbol')),
             'TYPE ENTRY : ' + _value(order.get('side')),
             'HARGA : ' + _value(order.get('price')),
             'LOT : ' + _value(order.get('lot')),
             'HARGA SL : ' + _value(order.get('sl'))]
    if kind == 'blocked':
        lines.append('NOTE : ' + _value(order.get('reason')))
    if kind == 'closed':
        lines.extend(['KOMISI : ' + _value(order.get('commission')), 'PNL : ' + _value(order.get('pnl')), '', 'DETAIL PORTOFOLIO'])
        try:
            ts = float(time.time() if timestamp is None else timestamp)
            tm = time.gmtime(ts + 7*3600)
            days = ('SENIN','SELASA','RABU','KAMIS','JUMAT','SABTU','MINGGU')
            lines.append('%s, %02d/%02d/%04d %02d:%02d WIB' % (days[tm.tm_wday],tm.tm_mday,tm.tm_mon,tm.tm_year,tm.tm_hour,tm.tm_min))
        except (ValueError,TypeError,OverflowError,OSError):
            lines.append('WAKTU : —')
        lines.extend(['NAMA AKUN : ' + _value(account.get('name')),
                      'SERVER AKUN : ' + _value(account.get('server')),
                      'JENIS AKUN : ' + _value(account.get('kind')),
                      'SALDO AKHIR : ' + _value(portfolio.get('balance')),
                      'PROFIT HARI INI : ' + _value(portfolio.get('daily_profit')),
                      'LOSS HARI INI : ' + _value(portfolio.get('daily_loss'))])
    return '\n'.join(lines)[:3900]


class Telegram:
    def __init__(self, path=None, sender=None):
        self.path = path or os.path.join('data', 'telegram_s4_local.json')
        self._sender = sender or _send
        self._lock = threading.RLock()
        self._submit_lock = threading.Lock()
        self._connections = []
        self._load_error = False
        self._generation = {}
        self._statuses = {}
        self._blocked_seen = set()
        self._queue = queue.Queue(maxsize=200)
        try:
            with open(self.path, encoding='utf-8') as f: cfg = json.load(f)
            if isinstance(cfg, dict) and isinstance(cfg.get('token'),str) and isinstance(cfg.get('chat_id'),str):
                # Legacy dibaca tanpa menghapus/menulis ulang file sampai ada perubahan.
                candidates = [{'id':'legacy-s4', 'name':'Sambungan lama', 'token':cfg['token'], 'chat_id':cfg['chat_id'], 'enabled':True}]
            elif isinstance(cfg,dict) and cfg.get('version') == 2 and isinstance(cfg.get('connections'),list):
                candidates=cfg['connections']
            else: raise ValueError('format konfigurasi tidak dikenal')
            seen=set()
            for c in candidates:
                if not isinstance(c,dict): raise ValueError('sambungan tidak valid')
                ident=c.get('id'); token=c.get('token'); chat=c.get('chat_id'); name=c.get('name')
                if (not isinstance(ident,str) or not ident or len(ident)>64 or ident in seen or
                    not isinstance(token,str) or not _TOKEN.fullmatch(token) or
                    not isinstance(chat,str) or not _CHAT.fullmatch(chat) or
                    not isinstance(name,str) or not name or len(name)>80 or
                    not isinstance(c.get('enabled'),bool)):
                    raise ValueError('sambungan tidak valid')
                if _TOKEN_IN_TEXT.search(name):
                    raise ValueError('nama berisi token')
                seen.add(ident);self._connections.append({'id':ident,'name':name,'token':token,'chat_id':chat,'enabled':c['enabled']})
                self._generation[ident]=0;self._statuses[ident]='BELUM DIUJI ULANG'
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError):
            self._connections = []
            self._load_error = True  # Jangan menimpa file lama yang tidak terbaca.
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()
        # Tidak mengirim notifikasi startup atau log umum.

    def status(self):
        with self._lock:
            result=[]
            for c in self._connections:
                chat=c['chat_id']; masked='*' * max(3,len(chat)-4) + chat[-4:]
                result.append({'id':c['id'],'name':c['name'],'chat_masked':masked,
                               'enabled':c['enabled'],'state':self._statuses.get(c['id'],'BELUM DIUJI ULANG')})
            state = 'KONFIGURASI LOKAL TIDAK TERBACA — TIDAK DITIMPA' if self._load_error else 'BELUM TERTAUT' if not result else 'TERTAUT' if any(c['enabled'] for c in result) else 'SEMUA NONAKTIF'
            return {'configured':bool(result),'state':state,'connections':result}

    def _save(self, connections):
        directory=os.path.dirname(os.path.abspath(self.path));os.makedirs(directory,exist_ok=True);tmp=None
        try:
            fd,tmp=tempfile.mkstemp(prefix='.tg_s4_',dir=directory)
            with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump({'version':2,'connections':connections},f,ensure_ascii=False)
            try:os.chmod(tmp,0o600)
            except OSError:pass
            os.replace(tmp,self.path);tmp=None
        finally:
            if tmp:
                try:os.unlink(tmp)
                except OSError:pass

    def submit(self, token, chat_id, name=''):
        if not self._submit_lock.acquire(blocking=False):return False,'Pengujian Telegram lain masih berlangsung'
        try:
            token,chat_id=str(token or '').strip(),str(chat_id or '').strip()
            name=' '.join(str(name or '').split()) or 'Sambungan Telegram'
            if not _TOKEN.fullmatch(token) or not _CHAT.fullmatch(chat_id) or len(name)>80 or _TOKEN_IN_TEXT.search(name):
                return False,'Format nama, token atau Chat ID tidak valid'
            with self._lock:
                if self._load_error:return False,'Konfigurasi lokal tidak terbaca; file lama tidak ditimpa'
                if any(c['token']==token and c['chat_id']==chat_id for c in self._connections):return False,'Sambungan bot dan Chat ID sudah ada'
            try: test_ok=self._sender(token,chat_id,'RBT FX S4: Telegram berhasil tertaut. Ini pesan uji sambungan.')
            except Exception: test_ok=False
            if not test_ok:
                return False,'Gagal kirim pesan uji. Periksa token, Chat ID, START bot dan internet.'
            with self._lock:
                if any(c['token']==token and c['chat_id']==chat_id for c in self._connections):return False,'Sambungan bot dan Chat ID sudah ada'
                if len(self._connections)>=50:return False,'Maksimum 50 sambungan'
                c={'id':uuid.uuid4().hex,'name':name,'token':token,'chat_id':chat_id,'enabled':True}
                new=self._connections+[c]
                try:self._save(new)
                except OSError:return False,'Pesan uji terkirim, tetapi konfigurasi gagal disimpan lokal'
                self._connections=new;self._generation[c['id']]=0;self._statuses[c['id']]='PESAN UJI TERKIRIM'
            return True,'TERTAUT — PESAN UJI TERKIRIM'
        finally:self._submit_lock.release()

    def change(self, ident, action):
        if not isinstance(ident,str) or action not in ('enable','disable','delete'):return False,'Permintaan tidak valid'
        with self._lock:
            old=next((c for c in self._connections if c['id']==ident),None)
            if old is None:return False,'Sambungan tidak ditemukan'
            new=[dict(c) for c in self._connections if not (action=='delete' and c['id']==ident)]
            if action!='delete':next(c for c in new if c['id']==ident)['enabled']=action=='enable'
            try:self._save(new)
            except OSError:return False,'Perubahan gagal disimpan lokal'
            self._connections=new;self._generation[ident]=self._generation.get(ident,0)+1
            if action=='delete':self._statuses.pop(ident,None)
            elif action=='enable':self._statuses[ident]='BELUM DIUJI ULANG'
        return True,'Perubahan tersimpan'

    def log(self, tag, message):
        """Tidak meneruskan log umum ke Telegram."""
        return None

    def event(self, kind, owner, event_id, account=None, order=None, portfolio=None, timestamp=None):
        """Pintu notifikasi internal untuk strategi S4; bukan API eksekusi order."""
        if owner != 'S4' or kind not in ('entry','blocked','closed') or not isinstance(event_id,str) or not event_id.strip():
            return False
        with self._lock:
            key=(kind,event_id)
            if kind=='blocked' and key in self._blocked_seen:return False
            active=[c for c in self._connections if c['enabled']]
            if not active:return False
            text=format_event(kind,account,order,portfolio,timestamp)
            added=False
            for c in active:
                item=(c['id'],self._generation.get(c['id'],0),c['token'],c['chat_id'],text)
                try:self._queue.put_nowait(item);added=True
                except queue.Full:self._statuses[c['id']]='ANTREAN PENUH — PESAN TERLEWAT'
            if kind=='blocked' and added:self._blocked_seen.add(key)
            return added

    def _worker(self):
        while True:
            ident,gen,token,chat,text=self._queue.get()
            try:
                with self._lock:
                    current=next((c for c in self._connections if c['id']==ident),None)
                    valid=bool(current and current['enabled'] and current['token']==token and current['chat_id']==chat and self._generation.get(ident)==gen)
                if valid:
                    try: ok=self._sender(token,chat,text)
                    except Exception: ok=False
                    with self._lock:
                        if self._generation.get(ident)==gen:
                            self._statuses[ident]='PESAN TERKIRIM' if ok else 'GAGAL KIRIM — PERIKSA TELEGRAM/INTERNET'
                    time.sleep(1.0)
            finally:self._queue.task_done()
