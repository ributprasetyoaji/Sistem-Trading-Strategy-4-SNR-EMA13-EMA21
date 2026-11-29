"""Lot manual sebagai DRAFT saja. Tidak dipakai oleh engine untuk transaksi.

Format baru terpisah dari pair_lot.json lama. Persetujuan pengguna/validasi
volume terhadap simbol dan akun broker harus dilakukan ulang sebelum order.
"""
import copy
import json
import os
import re
import tempfile
import threading
from decimal import Decimal, InvalidOperation

SYMBOL=re.compile(r'^[A-Z0-9._-]{1,32}$')
LOT=re.compile(r'^(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,8})?$')


def normalize_symbol(symbol):
    if not isinstance(symbol,str) or not SYMBOL.fullmatch(symbol):raise ValueError('Pair draft tidak valid')
    return symbol


def normalize_lot(lot):
    if not isinstance(lot,str) or not LOT.fullmatch(lot):raise ValueError('Lot harus angka desimal, maksimal 8 angka di belakang koma')
    try:value=Decimal(lot)
    except InvalidOperation:raise ValueError('Lot tidak valid')
    if not value.is_finite() or not Decimal('0')<value<=Decimal('100000'):raise ValueError('Lot harus positif dan tidak lebih dari 100000')
    # Simpan string desimal tanpa rounding dan tanpa ketergantungan float.
    return format(value.normalize(),'f')


class LotDraftStore:
    def __init__(self,path='data/s4_lot_draft.json'):
        self.path=os.fspath(path);self.lock=threading.RLock();self.lots={};self.revision=0;self.error=False
        try:
            with open(self.path,encoding='utf-8') as f:d=json.load(f)
            if not isinstance(d,dict) or set(d)!={'revision','lots'} or isinstance(d['revision'],bool) or not isinstance(d['revision'],int) or d['revision']<0 or not isinstance(d['lots'],dict) or len(d['lots'])>500:raise ValueError('File tidak valid')
            self.lots={normalize_symbol(k):normalize_lot(v) for k,v in d['lots'].items()};self.revision=d['revision']
        except FileNotFoundError:pass
        except (OSError,ValueError,TypeError,KeyError):self.error=True
    def snapshot(self):
        with self.lock:return {'revision':self.revision,'lots':copy.deepcopy(self.lots),'error':self.error,
                               'broker_validated':False,'trading_active':False}
    def save_one(self,symbol,lot,revision):
        with self.lock:
            if self.error:raise ValueError('File lot draft rusak; tidak ditimpa')
            if isinstance(revision,bool) or not isinstance(revision,int) or revision!=self.revision:raise ValueError('Lot draft berubah; muat ulang')
            sym=normalize_symbol(symbol);clean=copy.deepcopy(self.lots)
            if lot=='':clean.pop(sym,None)
            else:clean[sym]=normalize_lot(lot)
            if len(clean)>500:raise ValueError('Terlalu banyak pair')
            rev=self.revision+1;parent=os.path.dirname(os.path.abspath(self.path));os.makedirs(parent,exist_ok=True);tmp=None
            try:
                with tempfile.NamedTemporaryFile('w',dir=parent,encoding='utf-8',prefix='.lotdraft_',delete=False) as f:
                    tmp=f.name;json.dump({'revision':rev,'lots':clean},f,allow_nan=False);f.flush();os.fsync(f.fileno())
                os.replace(tmp,self.path);tmp=None
            finally:
                if tmp:
                    try:os.unlink(tmp)
                    except OSError:pass
            self.lots=clean;self.revision=rev
            return self.snapshot()
