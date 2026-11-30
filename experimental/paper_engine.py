"""Experimental generic entry/exit lifecycle with an in-memory fake broker.

No strategy and NO real MT5 adapter. The exact PaperBroker type is required; the
module is not used by the dashboard or startup script. This is only a test bed.
It cannot establish that a real trade or protective management will succeed.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import math
import os
import sqlite3
import threading
from types import SimpleNamespace

from cc_s4_schedule import DashboardDraft, ScheduleStore, evaluate_pair_controls, evaluate_news_close_warning


def num(x, *, positive=True):
    if isinstance(x, bool): raise ValueError('ANGKA_INVALID')
    try: n = Decimal(str(x))
    except (InvalidOperation, ValueError, TypeError): raise ValueError('ANGKA_INVALID')
    if not n.is_finite() or (positive and n <= 0): raise ValueError('ANGKA_INVALID')
    return n


@dataclass(frozen=True)
class PaperSignal:
    """Generic supplied candidate, NOT a strategy or broker signal."""
    signal_id: str
    symbol: str
    side: str
    sl: str
    tp: str


class PaperBroker:
    """Exact fake class only; all effects remain in Python memory."""
    def __init__(self, *, now, symbol='XAUUSDm'):
        self.lock = threading.RLock()
        self.account = ('FAKE-DEMO', '123')
        self.mode = 'DEMO'
        self.connected = True
        self.allowed = True
        self.pending = []
        self.positions = {}
        self.counter = 0
        self.symbol = symbol
        self.info = SimpleNamespace(volume_min=.01, volume_max=100, volume_step=.01,
                                    currency_base='XAU', currency_profit='USD')
        self.bid = Decimal('2000'); self.ask = Decimal('2000.2')
        self.tick_time = now
        self.behavior = 'done'
        self.actions = 0

    def _open_fake(self, signal, lot, entry):
        self.actions += 1
        if self.behavior == 'reject': return None
        self.counter += 1
        ticket = self.counter
        self.positions[ticket] = {'ticket':ticket,'symbol':signal.symbol,'side':signal.side,
            'volume':str(lot),'sl':str(signal.sl),'tp':str(signal.tp), 'entry':str(entry),'owner':'S4-FAKE'}
        if self.behavior == 'timeout_after_open': raise TimeoutError('fake response lost')
        return ticket

    def _close_fake(self, ticket):
        self.actions += 1
        if self.behavior == 'reject': return False
        self.positions.pop(ticket)
        if self.behavior == 'timeout_after_close': raise TimeoutError('fake response lost')
        return True


class PaperEngine:
    """Journal-backed fake lifecycle; never use for demo or real orders."""
    def __init__(self, broker, data_dir, journal_path, *, max_risk, contract_size):
        if type(broker) is not PaperBroker: raise TypeError('HANYA_PAPER_BROKER_INTERNAL')
        self.broker=broker;self.data_dir=os.fspath(data_dir);self.path=os.path.abspath(journal_path)
        self.max_risk=num(max_risk);self.contract_size=num(contract_size)

    @classmethod
    def bootstrap_new(cls, broker, data_dir, journal_path, *, max_risk, contract_size):
        engine=cls(broker,data_dir,journal_path,max_risk=max_risk,contract_size=contract_size)
        os.makedirs(os.path.dirname(engine.path),exist_ok=True)
        fd=os.open(engine.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        con=sqlite3.connect(engine.path)
        try:
            con.execute('PRAGMA synchronous=FULL')
            con.execute('CREATE TABLE meta(server TEXT NOT NULL, login TEXT NOT NULL)')
            con.execute('INSERT INTO meta VALUES (?,?)',broker.account)
            con.execute("CREATE TABLE entries(signal TEXT PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('ATTEMPTED','OPEN','CLOSED')), ticket INTEGER UNIQUE)")
            con.execute("CREATE TABLE exits(id INTEGER PRIMARY KEY, signal TEXT NOT NULL, ticket INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('ATTEMPTED','DONE'))) ")
            con.commit()
        finally:con.close()
        return engine

    def _db(self):
        if not os.path.isfile(self.path) or os.path.getsize(self.path)==0: raise ValueError('JOURNAL_TIDAK_TERSEDIA')
        from pathlib import Path
        con=sqlite3.connect(Path(self.path).as_uri()+'?mode=rw',uri=True,isolation_level=None,timeout=5)
        try:
            con.execute('PRAGMA synchronous=FULL');con.execute('BEGIN IMMEDIATE')
            if con.execute('SELECT server,login FROM meta').fetchall()!=[self.broker.account]:raise ValueError('IDENTITAS_JOURNAL_BERUBAH')
            return con
        except Exception:con.close();raise

    def _settings(self):
        cfg=DashboardDraft(os.path.join(self.data_dir,'dashboard_draft.json'))
        settings={'error':False,'data':cfg.snapshot()}
        schedule=ScheduleStore(os.path.join(self.data_dir,'s4_schedule.json')).snapshot()
        return settings,schedule

    def _common(self, now):
        b=self.broker
        if type(b) is not PaperBroker: raise ValueError('HANYA_PAPER_BROKER_INTERNAL')
        if not b.connected or not b.allowed or b.mode!='DEMO':raise ValueError('FAKE_AKUN_TIDAK_VALID')
        if isinstance(now,bool) or not math.isfinite(float(now)) or float(now)<=0:raise ValueError('WAKTU_INVALID')
        if not math.isfinite(float(b.tick_time)) or not 0<=float(now)-float(b.tick_time)<=15:raise ValueError('TICK_FAKE_TIDAK_MUTAKHIR')
        bid=num(b.bid);ask=num(b.ask)
        if bid>ask:raise ValueError('SPREAD_FAKE_INVALID')
        return bid,ask

    @staticmethod
    def _fail(reason): return {'ok':False,'reason':reason,'paper_only':True,'real_order_sent':False}

    def enter(self, signal, *, now):
        """Process one external *fake* candidate. No retries after unknown send."""
        con=None
        try:
            if type(signal) is not PaperSignal or not isinstance(signal.signal_id,str) or not 0<len(signal.signal_id)<=128:raise ValueError('SINYAL_INVALID')
            if signal.side not in ('BUY','SELL') or signal.symbol!=self.broker.symbol:raise ValueError('SINYAL_INVALID')
            with self.broker.lock:
                b=self.broker;bid,ask=self._common(now)
                settings,schedule=self._settings()
                control=evaluate_pair_controls(symbol=signal.symbol,settings=settings,schedule=schedule,now=now,symbol_info=b.info)
                if not control['config_ready']:raise ValueError(control['reason'])
                if any(p['symbol'].upper()==signal.symbol.upper() for p in b.positions.values()):raise ValueError('PAIR_SUDAH_MEMILIKI_POSISI')
                if any(p.upper()==signal.symbol.upper() for p in b.pending):raise ValueError('PENDING_ORDER_PAIR_ADA')
                lot=num(control['lot']);sl=num(signal.sl);tp=num(signal.tp);entry=ask if signal.side=='BUY' else bid
                if signal.side=='BUY' and not sl<bid<ask<tp:raise ValueError('SL_TP_FAKE_INVALID')
                if signal.side=='SELL' and not tp<bid<ask<sl:raise ValueError('SL_TP_FAKE_INVALID')
                if abs(entry-sl)*lot*self.contract_size>self.max_risk:raise ValueError('RISIKO_FAKE_MELEBIHI_BATAS')
                con=self._db()
                if con.execute("SELECT count(*) FROM entries WHERE state='ATTEMPTED'").fetchone()[0] or con.execute("SELECT count(*) FROM exits WHERE state='ATTEMPTED'").fetchone()[0]:raise ValueError('HASIL_FAKE_BELUM_DIREKONSILIASI')
                open_rows=con.execute("SELECT symbol,ticket FROM entries WHERE state='OPEN'").fetchall()
                for sym,ticket in open_rows:
                    pos=b.positions.get(ticket)
                    if not pos or pos['symbol'].upper()!=sym or pos['owner']!='S4-FAKE':raise ValueError('POSISI_FAKE_BELUM_DIREKONSILIASI')
                if any(p['owner']=='S4-FAKE' and ticket not in {r[1] for r in open_rows} for ticket,p in b.positions.items()):raise ValueError('POSISI_FAKE_TIDAK_DIKENAL')
                if con.execute('SELECT 1 FROM entries WHERE signal=?',(signal.signal_id,)).fetchone():raise ValueError('SINYAL_SUDAH_DIPAKAI')
                con.execute("INSERT INTO entries(signal,symbol,side,state) VALUES (?,?,?,'ATTEMPTED')",(signal.signal_id,signal.symbol.upper(),signal.side))
                con.commit();con.close();con=None
                ticket=b._open_fake(signal,lot,entry)
                p=b.positions.get(ticket)
                if not p or p['symbol']!=signal.symbol or p['owner']!='S4-FAKE' or p['side']!=signal.side or num(p['volume'])!=lot or num(p['sl'])!=sl or num(p['tp'])!=tp:raise ValueError('HASIL_FAKE_TIDAK_PASTI')
                con=self._db();cur=con.execute("UPDATE entries SET state='OPEN',ticket=? WHERE signal=? AND state='ATTEMPTED'",(ticket,signal.signal_id))
                if cur.rowcount!=1:raise ValueError('JOURNAL_INVALID')
                con.commit();con.close();con=None
                return {'ok':True,'reason':'OPEN_FAKE','ticket':ticket,'paper_only':True,'real_order_sent':False}
        except (ValueError,TypeError,InvalidOperation,sqlite3.Error,OSError,OverflowError,TimeoutError,KeyError) as e:
            return self._fail(str(e) if isinstance(e,ValueError) else 'HASIL_FAKE_TIDAK_PASTI')
        finally:
            if con:con.rollback();con.close()

    def exit(self, ticket, *, now, reason):
        """Close only a verified journal-owned fake position."""
        con=None
        try:
            if type(ticket) is not int or ticket<=0 or reason not in ('SIGNAL','NEWS'):raise ValueError('EXIT_FAKE_INVALID')
            with self.broker.lock:
                b=self.broker;self._common(now);p=b.positions.get(ticket)
                if p is None:raise ValueError('POSISI_FAKE_TIDAK_DITEMUKAN')
                con=self._db()
                row=con.execute("SELECT signal,symbol FROM entries WHERE ticket=? AND state='OPEN'",(ticket,)).fetchone()
                if row is None or p['owner']!='S4-FAKE' or p['symbol'].upper()!=row[1]:raise ValueError('POSISI_FAKE_BUKAN_MILIK_S4')
                if con.execute("SELECT count(*) FROM exits WHERE state='ATTEMPTED' AND ticket=?",(ticket,)).fetchone()[0]:raise ValueError('EXIT_FAKE_BELUM_DIREKONSILIASI')
                if reason=='NEWS':
                    settings,schedule=self._settings()
                    warn=evaluate_news_close_warning(symbol=p['symbol'],settings=settings,schedule=schedule,now=now,symbol_info=b.info)
                    if warn!='TUTUP_NEWS_PERLU_DITANGANI':raise ValueError('NEWS_FAKE_TIDAK_MEMERLUKAN_CLOSE')
                con.execute("INSERT INTO exits(signal,ticket,state) VALUES (?,?,'ATTEMPTED')",(row[0],ticket));action=con.execute('SELECT last_insert_rowid()').fetchone()[0]
                con.commit();con.close();con=None
                if not b._close_fake(ticket) or ticket in b.positions:raise ValueError('HASIL_EXIT_FAKE_TIDAK_PASTI')
                con=self._db()
                if con.execute("UPDATE entries SET state='CLOSED' WHERE signal=? AND ticket=? AND state='OPEN'",(row[0],ticket)).rowcount!=1:raise ValueError('JOURNAL_INVALID')
                if con.execute("UPDATE exits SET state='DONE' WHERE id=? AND state='ATTEMPTED'",(action,)).rowcount!=1:raise ValueError('JOURNAL_INVALID')
                con.commit();con.close();con=None
                return {'ok':True,'reason':'CLOSE_FAKE','paper_only':True,'real_order_sent':False}
        except (ValueError,TypeError,InvalidOperation,sqlite3.Error,OSError,OverflowError,TimeoutError,KeyError) as e:
            return self._fail(str(e) if isinstance(e,ValueError) else 'HASIL_EXIT_FAKE_TIDAK_PASTI')
        finally:
            if con:con.rollback();con.close()

    def cycle(self, *, now, candidate=None, exit_tickets=()):
        """Single fake cycle: manage positions first, then at most one entry.

        This is not a scheduler or strategy. A caller provides candidates and
        explicit exit tickets; news warning is evaluated without entry lot.
        """
        con=None
        out={'ok':False,'reason':'SIKLUS_FAKE_GAGAL','exits':[],
             'entry':None,'paper_only':True,'real_order_sent':False}
        try:
            if not isinstance(exit_tickets,(tuple,list)) or any(type(t) is not int or t<=0 for t in exit_tickets) or len(set(exit_tickets))!=len(exit_tickets):raise ValueError('EXIT_FAKE_INVALID')
            with self.broker.lock:
                b=self.broker;self._common(now)
                settings,schedule=self._settings()
                con=self._db()
                if con.execute("SELECT count(*) FROM entries WHERE state='ATTEMPTED'").fetchone()[0] or con.execute("SELECT count(*) FROM exits WHERE state='ATTEMPTED'").fetchone()[0]:raise ValueError('HASIL_FAKE_BELUM_DIREKONSILIASI')
                rows=con.execute("SELECT symbol,ticket FROM entries WHERE state='OPEN'").fetchall()
                con.rollback();con.close();con=None
                owned={ticket for _,ticket in rows}
                if any(p.get('owner')=='S4-FAKE' and t not in owned for t,p in b.positions.items()):raise ValueError('POSISI_FAKE_TIDAK_DIKENAL')
                if any(t not in owned for t in exit_tickets):raise ValueError('POSISI_FAKE_BUKAN_MILIK_S4')
                plans=[]
                for symbol,ticket in rows:
                    p=b.positions.get(ticket)
                    if not p or p.get('owner')!='S4-FAKE' or p.get('symbol','').upper()!=symbol:raise ValueError('POSISI_FAKE_BELUM_DIREKONSILIASI')
                    warning=evaluate_news_close_warning(symbol=p['symbol'],settings=settings,schedule=schedule,now=now,symbol_info=b.info)
                    if warning=='TIDAK_DIKETAHUI':raise ValueError('NEWS_FAKE_TIDAK_DIKETAHUI')
                    if warning=='TUTUP_NEWS_PERLU_DITANGANI':plans.append((ticket,'NEWS'))
                    elif ticket in exit_tickets:plans.append((ticket,'SIGNAL'))
                for ticket,reason in plans:
                    result=self.exit(ticket,now=now,reason=reason);out['exits'].append({'ticket':ticket,'reason':reason,'result':result})
                    if not result['ok']:raise ValueError('EXIT_FAKE_BELUM_SELESAI')
                # Avoid immediate reopen on the same cycle after any close.
                if plans:
                    out.update(ok=True,reason='EXIT_FAKE_SELESAI_TANPA_ENTRY');return out
                if candidate is not None:
                    result=self.enter(candidate,now=now);out['entry']=result
                    if not result['ok']:raise ValueError(result['reason'])
                out.update(ok=True,reason='SIKLUS_FAKE_SELESAI');return out
        except (ValueError,TypeError,InvalidOperation,sqlite3.Error,OSError,OverflowError,TimeoutError,KeyError) as e:
            out['reason']=str(e) if isinstance(e,ValueError) else 'SIKLUS_FAKE_GAGAL_TERTUTUP'
            return out
        finally:
            if con:con.rollback();con.close()
