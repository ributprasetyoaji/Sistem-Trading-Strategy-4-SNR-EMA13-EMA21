"""Jadwal lokal S4. Penyimpanan saja; tidak mengaktifkan trading."""
from datetime import datetime, timedelta, timezone
import copy
import json
import os
import re
import tempfile
import threading

WIB = timezone(timedelta(hours=7))
SYMBOL = re.compile(r'^[A-Za-z0-9._-]{1,32}$')
CURRENCY = re.compile(r'^[A-Z]{3}$')
DAYS = ('SENIN','SELASA','RABU','KAMIS','JUMAT','SABTU','MINGGU')
EMPTY = {'news': {'start':'', 'end':'', 'events':[]}, 'weekend':[]}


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
        try:
            with open(path,encoding='utf-8') as f: obj=json.load(f)
            if not isinstance(obj,dict) or set(obj) not in ({'revision','data'}, {'revision','data','news_confirmed'}) or isinstance(obj['revision'],bool) or not isinstance(obj['revision'],int) or obj['revision']<0:
                raise ValueError('File tidak valid')
            self.data=validate(obj['data']);self.revision=obj['revision']
            self.news_confirmed=obj.get('news_confirmed',False)
            if not isinstance(self.news_confirmed,bool) or (self.news_confirmed and not self.data['news']['start']):raise ValueError('Konfirmasi tidak valid')
        except FileNotFoundError:pass
        except (OSError,ValueError,TypeError,KeyError):self.error=True
    def snapshot(self):
        with self.lock:return {'revision':self.revision,'data':copy.deepcopy(self.data),'error':self.error,'trading_active':False,'news_confirmed':self.news_confirmed}
    def save(self,data,revision,news_confirmed=None):
        with self.lock:
            if self.error:raise ValueError('File jadwal rusak; tidak ditimpa')
            if isinstance(revision,bool) or not isinstance(revision,int) or revision!=self.revision:raise ValueError('Jadwal berubah; muat ulang')
            clean=validate(data);rev=self.revision+1
            if news_confirmed is not None and not isinstance(news_confirmed,bool):raise ValueError('Konfirmasi harus boolean')
            if news_confirmed is None:
                confirmed=self.news_confirmed if clean['news']==self.data['news'] else False
            else:confirmed=news_confirmed
            if confirmed and not clean['news']['start']:raise ValueError('Rentang news harus diisi sebelum konfirmasi')
            parent=os.path.dirname(os.path.abspath(self.path));os.makedirs(parent,exist_ok=True);tmp=None
            try:
                with tempfile.NamedTemporaryFile('w',dir=parent,encoding='utf-8',prefix='.jadwal_',delete=False) as f:
                    tmp=f.name;json.dump({'revision':rev,'data':clean,'news_confirmed':confirmed},f,ensure_ascii=False,allow_nan=False)
                    f.flush();os.fsync(f.fileno())
                os.replace(tmp,self.path);tmp=None
            finally:
                if tmp:
                    try:os.unlink(tmp)
                    except OSError:pass
            self.data=clean;self.revision=rev;self.news_confirmed=confirmed
            return self.snapshot()
