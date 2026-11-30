"""Konfigurasi dan evaluator filter WIB S4. Tidak membuka atau menutup posisi."""
from datetime import datetime, timedelta, timezone
import copy
import json
import os
import re
import tempfile
import threading
from contextlib import contextmanager

WIB = timezone(timedelta(hours=7))
SYMBOL = re.compile(r'^[A-Za-z0-9._-]{1,32}$')
CURRENCY = re.compile(r'^[A-Z]{3}$')
DAYS = ('SENIN','SELASA','RABU','KAMIS','JUMAT','SABTU','MINGGU')
EMPTY = {'news': {'start':'', 'end':'', 'events':[]}, 'weekend':[]}


@contextmanager
def _writer_lock(path):
    """Advisory lock shared by cooperating processes; never remove the lock file."""
    parent=os.path.dirname(os.path.abspath(path));os.makedirs(parent,exist_ok=True)
    lock_path=os.path.abspath(path)+'.lock'
    with open(lock_path,'a+b') as f:
        f.seek(0,os.SEEK_END)
        if f.tell()==0:
            f.write(b'0');f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_LOCK,1)
            try:yield
            finally:
                f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX)
            try:yield
            finally:fcntl.flock(f.fileno(),fcntl.LOCK_UN)


def _disk_bytes(path):
    try:
        with open(path,'rb') as f:return f.read()
    except FileNotFoundError:return None


def _check_unchanged(path, expected):
    if _disk_bytes(path)!=expected:
        raise ValueError('Pengaturan berubah di proses lain; tutup dan buka kembali dashboard')


def _date(text):
    if not isinstance(text,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',text):
        raise ValueError('Tanggal harus YYYY-MM-DD')
    return datetime.strptime(text,'%Y-%m-%d').date()


def _clock(text):
    if not isinstance(text,str) or not re.fullmatch(r'\d{2}:\d{2}',text):
        raise ValueError('Jam harus HH:MM WIB')
    try:return datetime.strptime(text,'%H:%M').time()
    except ValueError:raise ValueError('Jam tidak valid')


def validate(data):
    if not isinstance(data,dict) or set(data)!={'news','weekend'}:
        raise ValueError('Format jadwal tidak valid')
    n=data['news']; w=data['weekend']
    if not isinstance(n,dict) or set(n)!={'start','end','events'} or not isinstance(n['events'],list) or len(n['events'])>500:
        raise ValueError('Format daftar news tidak valid')
    start,end=n['start'],n['end']
    if start or end:
        a,b=_date(start),_date(end)
        if b<a or (b-a).days>366:raise ValueError('Rentang tanggal news tidak valid')
    elif n['events']:
        raise ValueError('Isi rentang kalender news terlebih dahulu')
    events=[]
    for ev in n['events']:
        if not isinstance(ev,dict) or set(ev)!={'date','time','currency','title'}:
            raise ValueError('Format news tidak valid')
        date=_date(ev['date']);_clock(ev['time']);c=ev['currency'];title=ev['title']
        if date<a or date>b:raise ValueError('Tanggal news di luar rentang')
        if not isinstance(c,str) or not CURRENCY.fullmatch(c):raise ValueError('Mata uang news harus 3 huruf')
        if not isinstance(title,str) or len(title)>80 or '|' in title or any(ord(ch)<32 for ch in title):raise ValueError('Nama news tidak valid')
        events.append(dict(ev))
    if not isinstance(w,list) or len(w)>300:raise ValueError('Daftar weekend tidak valid')
    result=[]; seen=set()
    for row in w:
        if not isinstance(row,dict) or set(row)!={'symbol','always_open','close_day','close_time','open_day','open_time'}:
            raise ValueError('Format weekend tidak valid')
        symbol=row['symbol']
        if not isinstance(symbol,str) or not SYMBOL.fullmatch(symbol) or symbol.upper() in seen:raise ValueError('Pair weekend tidak valid atau duplikat')
        seen.add(symbol.upper())
        if not isinstance(row['always_open'],bool):raise ValueError('Status 24 jam tidak valid')
        if not row['always_open']:
            for k in ('close_day','open_day'):
                if isinstance(row[k],bool) or not isinstance(row[k],int) or not 0<=row[k]<=6:raise ValueError('Hari weekend tidak valid')
            _clock(row['close_time']);_clock(row['open_time'])
            close=row['close_day']*1440+int(row['close_time'][:2])*60+int(row['close_time'][3:])
            op=row['open_day']*1440+int(row['open_time'][:2])*60+int(row['open_time'][3:])
            span=(op-close)%(7*1440)
            if not span or span+120>=7*1440:raise ValueError('Jadwal weekend tidak valid')
        else:
            if row['close_day']!=0 or row['open_day']!=0 or row['close_time']!='00:00' or row['open_time']!='00:00':
                raise ValueError('Data 24 jam tidak valid')
        result.append(dict(row))
    return {'news':{'start':start,'end':end,'events':events},'weekend':result}


class ScheduleStore:
    """Pembaruan atomik, memakai revisi agar tidak menimpa perubahan lain."""
    def __init__(self,path='data/s4_schedule.json'):
        self.path=path;self.lock=threading.RLock();self.revision=0
        self.data=copy.deepcopy(EMPTY);self.error=False;self.news_confirmed=False
        self._disk=None
        try:
            self._disk=_disk_bytes(path)
            if self._disk is None:raise FileNotFoundError(path)
            obj=json.loads(self._disk.decode('utf-8'))
            if not isinstance(obj,dict) or set(obj) not in ({'revision','data'},{'revision','data','news_confirmed'}) or type(obj.get('news_confirmed',False)) is not bool or isinstance(obj['revision'],bool) or not isinstance(obj['revision'],int) or obj['revision']<0:
                raise ValueError('File tidak valid')
            self.data=validate(obj['data']);self.revision=obj['revision'];self.news_confirmed=obj.get('news_confirmed',False)
        except FileNotFoundError:pass
        except (OSError,ValueError,TypeError,KeyError,UnicodeError):self.error=True
    def snapshot(self):
        with self.lock:return {'revision':self.revision,'data':copy.deepcopy(self.data),'error':self.error,'trading_active':False,'news_confirmed':self.news_confirmed}
    def save(self,data,revision,news_confirmed=None):
        with self.lock, _writer_lock(self.path):
            if self.error:raise ValueError('File jadwal rusak; tidak ditimpa')
            _check_unchanged(self.path,self._disk)
            if news_confirmed is None:news_confirmed=self.news_confirmed
            if type(news_confirmed) is not bool:raise ValueError('Konfirmasi kalender tidak valid')
            if isinstance(revision,bool) or not isinstance(revision,int) or revision!=self.revision:raise ValueError('Jadwal berubah; muat ulang')
            clean=validate(data);rev=self.revision+1
            parent=os.path.dirname(os.path.abspath(self.path));os.makedirs(parent,exist_ok=True);tmp=None
            try:
                with tempfile.NamedTemporaryFile('w',dir=parent,encoding='utf-8',prefix='.jadwal_',delete=False) as f:
                    tmp=f.name;json.dump({'revision':rev,'data':clean,'news_confirmed':news_confirmed},f,ensure_ascii=False,allow_nan=False)
                    f.flush();os.fsync(f.fileno())
                os.replace(tmp,self.path);tmp=None
            finally:
                if tmp:
                    try:os.unlink(tmp)
                    except OSError:pass
            self._disk=_disk_bytes(self.path)
            self.data=clean;self.revision=rev;self.news_confirmed=news_confirmed
            return self.snapshot()


class DashboardDraft:
    """Local settings read by the monitor; not an order authorization.

    Telegram credentials are plaintext. Protect the folder with OS permissions.
    """
    def __init__(self,path='data/dashboard_draft.json'):
        self.path=path;self.lock=threading.RLock();self.error=False
        self.data={'version':1,'power':False,'pairs':{},'parameters':'',
                   'telegram':{'token':'','chat_id':''}}
        self._disk=None
        try:
            self._disk=_disk_bytes(path)
            if self._disk is None:raise FileNotFoundError(path)
            data=json.loads(self._disk.decode('utf-8'))
            self.data=self._validate(data)
        except FileNotFoundError:pass
        except (OSError,ValueError,TypeError,KeyError,UnicodeError):self.error=True

    def _validate(self,data):
        from decimal import Decimal,InvalidOperation
        if not isinstance(data,dict) or set(data)!={'version','power','pairs','parameters','telegram'} or type(data['version']) is not int or data['version']!=1 or type(data['power']) is not bool:
            raise ValueError('Draft tidak valid')
        if not isinstance(data['pairs'],dict) or len(data['pairs'])>500:raise ValueError('Daftar pair tidak valid')
        for sym,row in data['pairs'].items():
            if not isinstance(sym,str) or not SYMBOL.fullmatch(sym) or not isinstance(row,dict) or set(row)!={'enabled','lot'} or type(row['enabled']) is not bool or not isinstance(row['lot'],str):
                raise ValueError('Data pair tidak valid')
            if row['lot']:
                try:n=Decimal(row['lot'])
                except InvalidOperation:raise ValueError('Lot tidak valid')
                if not n.is_finite() or n<=0 or n>100000:raise ValueError('Lot harus positif')
        if not isinstance(data['parameters'],str) or len(data['parameters'])>20000:raise ValueError('Parameter terlalu panjang')
        t=data['telegram']
        if not isinstance(t,dict) or set(t)!={'token','chat_id'} or any(not isinstance(t[k],str) or len(t[k])>256 for k in t):raise ValueError('Pengaturan Telegram tidak valid')
        return copy.deepcopy(data)

    def snapshot(self):
        with self.lock:
            if self.error:raise ValueError('File draft rusak; tidak akan ditimpa')
            return copy.deepcopy(self.data)

    def save(self,data):
        with self.lock, _writer_lock(self.path):
            if self.error:raise ValueError('File draft rusak; tidak akan ditimpa')
            _check_unchanged(self.path,self._disk)
            clean=self._validate(data)
            parent=os.path.dirname(os.path.abspath(self.path));os.makedirs(parent,exist_ok=True);tmp=None
            try:
                with tempfile.NamedTemporaryFile('w',dir=parent,encoding='utf-8',prefix='.draft_',delete=False) as f:
                    tmp=f.name
                    try:os.chmod(tmp,0o600)
                    except OSError:pass
                    json.dump(clean,f,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
                os.replace(tmp,self.path);tmp=None
            finally:
                if tmp:
                    try:os.unlink(tmp)
                    except OSError:pass
            self._disk=_disk_bytes(self.path)
            self.data=clean
            return self.snapshot()


def evaluate_news_close_warning(*,symbol,settings,schedule,now,symbol_info):
    """Informational warning, NOT a close authorization or order.

    Independent of entry lot, power and weekend, but only for enabled pairs.
    Returns UNKNOWN on missing information instead of saying there is no risk.
    """
    import math
    try:
        if not isinstance(symbol,str) or not SYMBOL.fullmatch(symbol):raise ValueError()
        if not isinstance(settings,dict) or settings.get('error') is not False:raise ValueError()
        row=settings['data']['pairs'].get(symbol.upper())
        if row is None:return 'PAIR_OFF'
        if type(row.get('enabled')) is not bool:raise ValueError()
        if not row['enabled']:return 'PAIR_OFF'
        if isinstance(now,bool) or not math.isfinite(float(now)) or float(now)<=0:raise ValueError()
        now=float(now)
        if not isinstance(schedule,dict) or schedule.get('error') is not False or schedule.get('news_confirmed') is not True:raise ValueError()
        news=validate(schedule['data'])['news']
        if not news['start'] or not news['end']:raise ValueError()
        start=datetime.strptime(news['start'],'%Y-%m-%d').replace(tzinfo=WIB).timestamp()
        end=(datetime.strptime(news['end'],'%Y-%m-%d')+timedelta(days=1)).replace(tzinfo=WIB).timestamp()
        if start>now-1800 or end<now+3600:raise ValueError()
        currencies={str(symbol_info.currency_base).upper(),str(symbol_info.currency_profit).upper()}
        if any(not CURRENCY.fullmatch(c) for c in currencies):raise ValueError()
        for ev in news['events']:
            t=datetime.strptime(ev['date']+' '+ev['time'],'%Y-%m-%d %H:%M').replace(tzinfo=WIB).timestamp()
            if ev['currency'] in currencies and t-1800<=now<t+1800:return 'TUTUP_NEWS_PERLU_DITANGANI'
        return 'TIDAK_ADA_NEWS_TUTUP'
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError):
        return 'TIDAK_DIKETAHUI'


def evaluate_pair_controls(*, symbol, settings, schedule, now, symbol_info):
    """Evaluate current settings; never authorize trading or mutate MT5.

    News mapping is limited to broker currency_base / currency_profit metadata;
    both must exist. Calendar completeness must be expressly confirmed by user.
    News close is only an intent; no ownership or actual close is implemented.
    """
    from decimal import Decimal, InvalidOperation
    import math
    out={'config_ready':False,'reason':'DATA_TIDAK_VALID','news':'BELUM_SIAP',
         'weekend':'BELUM_SIAP','news_close_intent':False,'order_allowed':False}
    warning=evaluate_news_close_warning(symbol=symbol,settings=settings,schedule=schedule,now=now,symbol_info=symbol_info)
    out['news_close_warning']=warning
    out['news_close_intent']=warning=='TUTUP_NEWS_PERLU_DITANGANI'
    try:
        if isinstance(now,bool) or not math.isfinite(float(now)) or float(now)<=0:raise ValueError('WAKTU_INVALID')
        now=float(now)
        if not isinstance(symbol,str) or not SYMBOL.fullmatch(symbol):raise ValueError('SYMBOL_INVALID')
        if not isinstance(settings,dict) or settings.get('error'):raise ValueError('KONFIGURASI_INVALID')
        cfg=settings.get('data')
        if not isinstance(cfg,dict):raise ValueError('KONFIGURASI_INVALID')
        if cfg.get('power') is not True:raise ValueError('SISTEM_OFF')
        row=cfg.get('pairs',{}).get(symbol.upper())
        if not isinstance(row,dict) or row.get('enabled') is not True:raise ValueError('PAIR_OFF')
        lot=row.get('lot')
        try:v=Decimal(lot)
        except (InvalidOperation,TypeError):raise ValueError('LOT_BELUM_DIISI')
        if not v.is_finite() or v<=0:raise ValueError('LOT_INVALID')
        try:
            minimum=Decimal(str(symbol_info.volume_min));maximum=Decimal(str(symbol_info.volume_max));step=Decimal(str(symbol_info.volume_step))
            if not all(x.is_finite() and x>0 for x in (minimum,maximum,step)) or maximum<minimum:raise ValueError('SPESIFIKASI_LOT_TIDAK_TERSEDIA')
            if v<minimum or v>maximum or (v-minimum)%step!=0:raise ValueError('LOT_TIDAK_SESUAI_BROKER')
        except (AttributeError,InvalidOperation,TypeError):raise ValueError('SPESIFIKASI_LOT_TIDAK_TERSEDIA')
        if not isinstance(schedule,dict) or schedule.get('error') is not False:raise ValueError('JADWAL_TIDAK_TERSEDIA')
        data=validate(schedule['data'])
        n=data['news'];dt=datetime.fromtimestamp(now,WIB)
        if schedule.get('news_confirmed') is not True or not n['start'] or not n['end']:
            raise ValueError('KALENDER_NEWS_BELUM_DIKONFIRMASI')
        start=datetime.strptime(n['start'],'%Y-%m-%d').replace(tzinfo=WIB).timestamp()
        end=(datetime.strptime(n['end'],'%Y-%m-%d')+timedelta(days=1)).replace(tzinfo=WIB).timestamp()
        if start>now-1800 or end<now+3600:raise ValueError('CAKUPAN_NEWS_KURANG')
        try: currencies={str(symbol_info.currency_base).upper(),str(symbol_info.currency_profit).upper()}
        except AttributeError:raise ValueError('MATA_UANG_PAIR_TIDAK_TERSEDIA')
        if any(not CURRENCY.fullmatch(c) for c in currencies):raise ValueError('MATA_UANG_PAIR_TIDAK_TERSEDIA')
        relevant=[]
        for ev in n['events']:
            t=datetime.strptime(ev['date']+' '+ev['time'],'%Y-%m-%d %H:%M').replace(tzinfo=WIB).timestamp()
            if ev['currency'] in currencies:relevant.append(t)
        out['news']='BLOKIR' if any(t-3600<=now<t+1800 for t in relevant) else 'JELAS'
        out['news_close_intent']=any(t-1800<=now<t+1800 for t in relevant)
        rows=[r for r in data['weekend'] if r['symbol'].upper()==symbol.upper()]
        if len(rows)!=1:raise ValueError('JADWAL_WEEKEND_PAIR_BELUM_DIISI')
        weekend=rows[0]
        if weekend['always_open']:out['weekend']='24/7'
        else:
            def seconds(day,clock):return day*86400+int(clock[:2])*3600+int(clock[3:])*60
            close=seconds(weekend['close_day'],weekend['close_time'])
            opened=seconds(weekend['open_day'],weekend['open_time'])
            cur=dt.weekday()*86400+dt.hour*3600+dt.minute*60+dt.second+dt.microsecond/1e6
            week=7*86400;begin=(close-7200)%week
            blocked=(cur-begin)%week<(opened-begin)%week
            out['weekend']='BLOKIR' if blocked else 'JELAS'
        if out['news']=='BLOKIR':raise ValueError('NEWS_BLOKIR')
        if out['weekend']=='BLOKIR':raise ValueError('WEEKEND_BLOKIR')
        out.update(config_ready=True,reason='FILTER_LULUS_TANPA_STRATEGI',lot=str(v))
    except (ValueError,TypeError,KeyError,OverflowError,OSError) as e:
        out['reason']=str(e) if isinstance(e,ValueError) else 'DATA_TIDAK_VALID'
    return out
