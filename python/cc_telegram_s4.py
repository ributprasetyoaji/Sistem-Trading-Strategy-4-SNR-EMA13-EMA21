"""Notifikasi Telegram S4. Konfigurasi lokal; pengiriman tidak memblokir trading."""
import json
import os
import queue
import re
import tempfile
import threading
import time
import urllib.parse
import urllib.request

_TOKEN = re.compile(r'^\d{5,15}:[A-Za-z0-9_-]{25,100}$')
_CHAT = re.compile(r'^-?\d{1,20}$')

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

_OPENER = urllib.request.build_opener(_NoRedirect())

def _send(token, chat_id, text):
    url = 'https://api.telegram.org/bot' + token + '/sendMessage'
    data = urllib.parse.urlencode({'chat_id': chat_id, 'text': text}).encode()
    request = urllib.request.Request(url, data=data, method='POST')
    # Exception/network bodies may contain credentials; never expose them.
    try:
        with _OPENER.open(request, timeout=8) as r:
            result = json.loads(r.read(65536).decode('utf-8'))
        return result.get('ok') is True
    except Exception:
        return False

class Telegram:
    def __init__(self, path=None, sender=None):
        self.path = path or os.path.join('data', 'telegram_s4_local.json')
        self._sender = sender or _send
        self._lock = threading.RLock()
        self._submit_lock = threading.Lock()
        self._cfg = None
        self._state = 'BELUM TERTAUT'
        self._queue = queue.Queue(maxsize=200)
        try:
            with open(self.path, encoding='utf-8') as f:
                cfg = json.load(f)
            if isinstance(cfg, dict) and isinstance(cfg.get('token'), str) and isinstance(cfg.get('chat_id'), str) and _TOKEN.fullmatch(cfg['token']) and _CHAT.fullmatch(cfg['chat_id']):
                self._cfg = cfg
                self._state = 'BELUM DIUJI ULANG'
        except (OSError, ValueError, TypeError):
            pass
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()
        if self._cfg:
            self._enqueue('RBT FX S4: koneksi Telegram diperiksa setelah restart.')

    def status(self):
        with self._lock:
            return {'configured': bool(self._cfg), 'state': self._state}

    def submit(self, token, chat_id):
        if not self._submit_lock.acquire(blocking=False):
            return False, 'Pengujian Telegram lain masih berlangsung'
        try:
            return self._submit(token, chat_id)
        finally:
            self._submit_lock.release()

    def _submit(self, token, chat_id):
        token, chat_id = str(token or '').strip(), str(chat_id or '').strip()
        if not _TOKEN.fullmatch(token) or not _CHAT.fullmatch(chat_id):
            return False, 'Format token atau Chat ID tidak valid'
        # Only save after Telegram confirms delivery, leaving prior config intact on failure.
        if not self._sender(token, chat_id, 'RBT FX S4: Telegram berhasil tertaut. Log sistem akan dikirim otomatis.'):
            return False, 'Gagal kirim pesan uji. Periksa token, Chat ID, START bot dan internet.'
        with self._lock:
            directory = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(directory, exist_ok=True)
            tmp = None
            try:
                fd, tmp = tempfile.mkstemp(prefix='.tg_s4_', dir=directory)
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump({'token': token, 'chat_id': chat_id}, f)
                try: os.chmod(tmp, 0o600)
                except OSError: pass
                os.replace(tmp, self.path)
                tmp = None
                self._cfg = {'token': token, 'chat_id': chat_id}
                self._state = 'TERTAUT — PESAN UJI TERKIRIM'
            except OSError:
                return False, 'Pesan uji terkirim, tetapi konfigurasi gagal disimpan lokal'
            finally:
                if tmp:
                    try: os.unlink(tmp)
                    except OSError: pass
        return True, 'TERTAUT — PESAN UJI TERKIRIM'

    def _enqueue(self, msg):
        with self._lock:
            cfg = dict(self._cfg) if self._cfg else None
        try: self._queue.put_nowait((cfg, msg))
        except queue.Full:
            with self._lock: self._state = 'ANTREAN PENUH — ADA LOG TERLEWAT'

    def log(self, tag, message):
        with self._lock:
            cfg = self._cfg
            if not cfg: return
            token = cfg['token']
        text = str(message).replace(token, '[TOKEN DIHAPUS]')
        text = re.sub(r'\b\d{5,15}:[A-Za-z0-9_-]{25,100}\b', '[TOKEN DIHAPUS]', text)
        text = re.sub(r'(?i)(password|token|secret)\s*[=:]\s*\S+', r'\1=[DIHAPUS]', text)
        self._enqueue('RBT FX S4 [%s] %s' % (str(tag)[:32], text[:3000]))

    def _worker(self):
        while True:
            cfg, text = self._queue.get()
            with self._lock: still_current = cfg is not None and self._cfg == cfg
            if still_current:
                ok = self._sender(cfg['token'], cfg['chat_id'], text)
                with self._lock:
                    if self._cfg == cfg:
                        self._state = 'TERTAUT — PESAN TERKIRIM' if ok else 'GAGAL KIRIM — PERIKSA TELEGRAM/INTERNET'
                time.sleep(1.0)
            self._queue.task_done()
