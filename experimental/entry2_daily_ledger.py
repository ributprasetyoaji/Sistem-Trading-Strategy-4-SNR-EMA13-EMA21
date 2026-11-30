"""Entry-2 S4-only daily-loss ledger, for isolated tests only.

Inputs are supplied by a caller, NOT read or verified against MT5. Never use
this module as an execution guard without validated S4 ownership, complete
broker history, a trustworthy midnight snapshot and restart reconciliation.
No orders, account access, automatic midnight capture, or exit management.
"""
import os
import sqlite3
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from .entry2_rules import in_idr

WIB=timezone(timedelta(hours=7))


def _day(ts):
    if isinstance(ts,bool) or not isinstance(ts,(int,float)) or not 0<ts<253402300799:
        raise ValueError('WAKTU_INVALID')
    try:return datetime.fromtimestamp(ts,WIB).strftime('%Y-%m-%d')
    except (ValueError,OverflowError,OSError):raise ValueError('WAKTU_INVALID')


def _total(realized, floating, currency, complete):
    if complete is not True:raise ValueError('DATA_PNL_S4_TIDAK_LENGKAP')
    return in_idr(realized,currency)+in_idr(floating,currency)


class SimulationLedger:
    """SQLite state only; input completeness/ownership are caller assertions.

    `realized` is cumulative net S4 realized P&L over a consistent verified
    history from before the baseline; `floating` includes all current S4
    floating profit plus applicable costs. Omissions, profit on manual trades,
    missing midnight data, or history discrepancies make results invalid.
    """
    def __init__(self,path, *, server, login, currency, magic):
        if (not isinstance(server,str) or not server or not isinstance(login,str) or not login
            or currency not in ('USD','IDR') or type(magic) is not int or magic<=0):raise ValueError('IDENTITAS_INVALID')
        self.path=os.path.abspath(os.fspath(path));self.identity=(server,login,currency,str(magic))
        if os.path.islink(self.path):raise ValueError('JOURNAL_TIDAK_AMAN')
        con=self._connect()
        try:
            con.execute('BEGIN IMMEDIATE')
            con.execute('CREATE TABLE IF NOT EXISTS identity (singleton INTEGER PRIMARY KEY CHECK(singleton=1),server TEXT NOT NULL,login TEXT NOT NULL,currency TEXT NOT NULL,magic TEXT NOT NULL)')
            con.execute('CREATE TABLE IF NOT EXISTS day_state (day TEXT PRIMARY KEY,baseline_idr TEXT NOT NULL,latched INTEGER NOT NULL CHECK(latched IN (0,1)),last_time REAL NOT NULL)')
            row=con.execute('SELECT server,login,currency,magic FROM identity WHERE singleton=1').fetchone()
            if row is None:con.execute('INSERT INTO identity VALUES(1,?,?,?,?)',self.identity)
            elif row!=self.identity:raise ValueError('IDENTITAS_JOURNAL_BERBEDA')
            con.commit()
        except Exception:con.rollback();raise
        finally:con.close()

    def _connect(self):
        if os.path.islink(self.path):raise ValueError('JOURNAL_TIDAK_AMAN')
        return sqlite3.connect(self.path,timeout=5,isolation_level=None)

    def set_midnight_reference(self, *, timestamp, realized, floating, complete, verified_midnight):
        if verified_midnight is not True:raise ValueError('REFERENSI_00_WIB_BELUM_TERVERIFIKASI')
        day=_day(timestamp);dt=datetime.fromtimestamp(timestamp,WIB)
        if (dt.hour,dt.minute,dt.second,dt.microsecond)!=(0,0,0,0):raise ValueError('REFERENSI_BUKAN_00_WIB')
        total=_total(realized,floating,self.identity[2],complete)
        con=self._connect()
        try:
            con.execute('BEGIN IMMEDIATE')
            if con.execute('SELECT 1 FROM day_state WHERE day=?',(day,)).fetchone():raise ValueError('REFERENSI_HARI_SUDAH_ADA')
            con.execute('INSERT INTO day_state VALUES(?,?,0,?)',(day,str(total),timestamp));con.commit()
        except Exception:con.rollback();raise
        finally:con.close()

    def observe(self, *, timestamp, realized, floating, complete):
        day=_day(timestamp);total=_total(realized,floating,self.identity[2],complete)
        con=self._connect()
        try:
            con.execute('BEGIN IMMEDIATE')
            row=con.execute('SELECT baseline_idr,latched,last_time FROM day_state WHERE day=?',(day,)).fetchone()
            if row is None:raise ValueError('REFERENSI_00_WIB_BELUM_TERSEDIA')
            base=Decimal(row[0]);latch=row[1];last=row[2]
            if not base.is_finite() or latch not in (0,1) or timestamp<last:raise ValueError('STATE_ATAU_WAKTU_TIDAK_VALID')
            pnl=total-base;latched=bool(latch or pnl<=-Decimal(810000))
            con.execute('UPDATE day_state SET latched=?,last_time=? WHERE day=?',(int(latched),timestamp,day));con.commit()
            return {'day':day,'pnl_idr':pnl,'loss_latched':latched,'allow_entry':not latched,
                    'broker_verified':False,'simulation_only':True}
        except Exception:con.rollback();raise
        finally:con.close()


class ExperimentalS4DailyGuard:
    """Injection point for S4-only P&L; collector verification is NOT implemented.

    An enabled engine with this injected guard can send demo requests. The
    collector must independently authenticate every S4 position/deal, include
    commissions and swap, detect incomplete history and supply a verified
    cumulative P&L snapshot. No such broker collector exists here. Therefore
    this class is for fake tests only; the shipped worker does NOT attach it.
    The booleans supplied by a collector are claims, not broker evidence.
    """
    def __init__(self, ledger, collector):
        if type(ledger) is not SimulationLedger or not callable(collector):raise ValueError('GUARD_S4_INVALID')
        self.ledger=ledger;self.collector=collector

    def check(self, *, account, journal_identity, now):
        if not isinstance(journal_identity,tuple) or len(journal_identity)!=3:raise ValueError('IDENTITAS_JOURNAL_INVALID')
        server,login,magic=journal_identity
        identity=(server,login,getattr(account,'currency',None),str(magic))
        if identity!=self.ledger.identity or (getattr(account,'server',None),str(getattr(account,'login',None)))!=(server,login):
            raise ValueError('IDENTITAS_GUARD_S4_TIDAK_COCOK')
        snapshot=self.collector(account=account,journal_identity=journal_identity,now=now)
        if not isinstance(snapshot,dict) or set(snapshot)!={'identity','timestamp','realized','floating','complete'}:raise ValueError('DATA_PNL_S4_TIDAK_LENGKAP')
        if snapshot['identity']!=identity:raise ValueError('IDENTITAS_GUARD_S4_TIDAK_COCOK')
        timestamp=snapshot['timestamp'];_day(timestamp)
        if not -2<=now-timestamp<=5:raise ValueError('DATA_PNL_S4_TIDAK_MUTAKHIR')
        result=self.ledger.observe(timestamp=timestamp,realized=snapshot['realized'],floating=snapshot['floating'],complete=snapshot['complete'])
        if result['loss_latched']:raise ValueError('BATAS_RUGI_S4_TERCAPAI')
        return result
