"""Persiapan latch daily-loss S4: penyimpanan lokal saja, TIDAK membuka order.

Belum terhubung engine/broker. Input waktu, identitas akun dan equity harus
berasal dari sumber tepercaya; live membutuhkan pemeriksaan integritas state,
rekonsiliasi broker, serta recheck atomik sebelum mengirim order.
"""
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

WIB = timezone(timedelta(hours=7))
LIMIT_IDR = Decimal('810000')
USD_TO_IDR = Decimal('18000')
SCHEMA = 1


def _decimal(x):
    if isinstance(x, bool): raise ValueError('EQUITY_INVALID')
    try: out = Decimal(str(x))
    except (InvalidOperation, ValueError): raise ValueError('EQUITY_INVALID')
    if not out.is_finite() or out < 0: raise ValueError('EQUITY_INVALID')
    return out


def _time(x):
    if isinstance(x, bool): raise ValueError('WAKTU_INVALID')
    n = float(x)
    if not math.isfinite(n) or n <= 0: raise ValueError('WAKTU_INVALID')
    return n, datetime.fromtimestamp(n, WIB).date().isoformat()


def _identity(server, login, currency):
    if not isinstance(server,str) or not server.strip() or len(server)>128:raise ValueError('SERVER_INVALID')
    if not isinstance(login,str) or not login.strip() or len(login)>128:raise ValueError('AKUN_INVALID')
    if currency not in ('IDR','USD'):raise ValueError('MATA_UANG_INVALID')
    return server.strip(),login.strip(),currency


class DailyLedger:
    def __init__(self, path): self.path=os.path.abspath(os.fspath(path))

    @classmethod
    def bootstrap_new(cls, path):
        """Khusus persiapan/uji: buat ledger baru; tidak menimpa file apa pun."""
        path=os.path.abspath(os.fspath(path));os.makedirs(os.path.dirname(path),exist_ok=True)
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        con=sqlite3.connect(path,timeout=2,isolation_level=None)
        try:
            con.execute('PRAGMA synchronous=FULL')
            con.execute('BEGIN IMMEDIATE')
            con.execute('CREATE TABLE meta (version INTEGER NOT NULL)')
            con.execute('INSERT INTO meta VALUES (?)',(SCHEMA,))
            con.execute('CREATE TABLE accounts (server TEXT NOT NULL, login TEXT NOT NULL, currency TEXT NOT NULL, day TEXT NOT NULL, baseline TEXT NOT NULL, latched INTEGER NOT NULL, last_time REAL NOT NULL, PRIMARY KEY(server,login))')
            con.commit()
        except Exception:
            con.rollback();raise
        finally:con.close()
        return cls(path)

    def check(self, *, server, login, currency, equity, now, connected):
        """Simpan baseline pertama hari WIB dan latch; error apa pun menolak entry.

        Snapshot account/equity, koneksi dan jam harus diverifikasi pemanggil.
        Ini bukan izin live, tidak menghentikan/mengubah posisi dan tidak
        menjamin ledger tidak dihapus/diganti. Bootstrap tidak otomatis.
        """
        def blocked(reason):return {'allow_entry':False,'reason':reason,'allow_live':False}
        try:
            if connected is not True:raise ValueError('AKUN_TIDAK_TERHUBUNG')
            server,login,currency=_identity(server,login,currency)
            equity=_decimal(equity); stamp,day=_time(now)
            # Tanpa CREATE: kehilangan database tidak boleh membuat baseline baru.
            if not os.path.isfile(self.path) or os.path.getsize(self.path)==0:
                return blocked('LEDGER_HILANG_ATAU_RUSAK')
            con=sqlite3.connect('file:'+self.path+'?mode=rw',uri=True,timeout=2,isolation_level=None)
            try:
                con.execute('PRAGMA synchronous=FULL');con.execute('BEGIN IMMEDIATE')
                if con.execute('SELECT version FROM meta').fetchall()!=[(SCHEMA,)]:raise ValueError('LEDGER_INVALID')
                row=con.execute('SELECT currency,day,baseline,latched,last_time FROM accounts WHERE server=? AND login=?',(server,login)).fetchone()
                if row is None:
                    if equity <= 0:raise ValueError('BASELINE_INVALID')
                    base=equity;latched=False
                    con.execute('INSERT INTO accounts VALUES (?,?,?,?,?,?,?)',(server,login,currency,day,str(base),0,stamp))
                else:
                    oldcur,old_day,old_base,old_latch,last_stamp=row
                    if oldcur!=currency:raise ValueError('MATA_UANG_BERUBAH')
                    if not isinstance(old_day,str) or not isinstance(last_stamp,(int,float)) or not math.isfinite(last_stamp) or old_latch not in (0,1):raise ValueError('LEDGER_INVALID')
                    if stamp < last_stamp or day < old_day:raise ValueError('WAKTU_MUNDUR')
                    if day>old_day:
                        if equity<=0:raise ValueError('BASELINE_INVALID')
                        base=equity;latched=False
                    else:
                        base=_decimal(old_base)
                        if base<=0:raise ValueError('LEDGER_INVALID')
                        latched=bool(old_latch)
                multiplier=USD_TO_IDR if currency=='USD' else Decimal(1)
                if equity*multiplier <= base*multiplier - LIMIT_IDR:latched=True
                con.execute('UPDATE accounts SET day=?,baseline=?,latched=?,last_time=? WHERE server=? AND login=?',
                            (day,str(base),int(latched),stamp,server,login))
                con.commit()
                return {'allow_entry':not latched,'reason':'DAILY_LOSS' if latched else 'DAILY_CLEAR',
                        'allow_live':False,'day_wib':day,'baseline':str(base),'latched':latched}
            except Exception:
                con.rollback();raise
            finally:con.close()
        except (sqlite3.Error,OSError,ValueError,TypeError,OverflowError):
            return blocked('DAILY_DATA_ATAU_LEDGER_INVALID')
