"""Experimental dashboard/MT5 demo bridge. No strategy is installed.

The default process uses no strategy provider. It does not create a journal,
choose risk limits, log into MT5 or change account. Manually enabling a valid
configuration may manage already journaled S4 demo positions, including real
close requests. Do not use against a funded terminal. No Windows/broker tests.
"""
import copy
import json
import re
import threading
import time
from pathlib import Path
from .mt5_demo_engine import Candidate, DemoEngine, DemoJournal, Limits


class ConnectedRuntime:
    def __init__(self, monitor, *, interval=2.0, strategy=None):
        if not 0.5<=float(interval)<=60:raise ValueError('INTERVAL_INVALID')
        self.monitor=monitor;self.interval=float(interval);self.strategy=strategy
        self.config_path=Path(monitor.data_dir)/'s4_demo_runtime.json'
        self.journal_path=Path(monitor.data_dir)/'s4_demo_runtime.sqlite'
        self._lock=threading.Lock();self._stop=threading.Event();self._thread=None
        self._events=[]
        self._latest={'worker_running':False,'engine_attached':False,'strategy_attached':strategy is not None,
                      'real_broker_tested':False,'state':'WORKER_BELUM_DIMULAI','updated_at':time.time()}
        self._event('INFO','Runtime S4 siap memulai; entry belum tentu aktif')

    def _event_locked(self, tag, message):
        ts=time.strftime('%d/%m %H:%M:%S WIB',time.gmtime(time.time()+25200))
        self._events.append({'ts':ts,'tag':tag,'msg':message})
        del self._events[:-100]

    def _event(self, tag, message):
        with self._lock:self._event_locked(tag,message)

    def _set(self, **values):
        with self._lock:
            state=values.get('state')
            if state is not None and state!=self._latest.get('state'):
                # Only known-shaped status codes enter the log; no exception
                # text or credentials are copied from untrusted providers.
                code=state if isinstance(state,str) and re.fullmatch(r'[A-Z0-9_]{1,100}',state) else 'RUNTIME_GAGAL'
                self._event_locked('INFO','STATUS S4: '+code.replace('_',' '))
            self._latest.update(values,updated_at=time.time())

    def _record_cycle(self, result, candidate=None):
        if not isinstance(result,dict):return
        for res in result.get('exits',[]):
            if not isinstance(res,dict) or res.get('attempted') is not True:continue
            ticket=res.get('ticket');suffix=' ticket '+str(ticket) if type(ticket) is int and ticket>0 else ''
            if res.get('ok') is True:self._event('CLOSE','Close S4 terverifikasi terbatas'+suffix)
            else:self._event('INFO','Permintaan close S4 belum terverifikasi'+suffix)
        res=result.get('entry')
        if isinstance(res,dict) and res.get('attempted') is True:
            side=candidate.side if type(candidate) is Candidate and candidate.side in ('BUY','SELL') else 'ENTRY'
            sym=candidate.symbol if type(candidate) is Candidate and isinstance(candidate.symbol,str) and re.fullmatch(r'[A-Za-z0-9._-]{1,32}',candidate.symbol) else ''
            desc=side+(' '+sym if sym else '')
            ticket=res.get('ticket');suffix=' ticket '+str(ticket) if type(ticket) is int and ticket>0 else ''
            if res.get('ok') is True:self._event(side,desc+' terverifikasi terbatas'+suffix)
            else:self._event('INFO',desc+' dikirim; hasil belum terverifikasi'+suffix)
            emergency=res.get('emergency_exit')
            if isinstance(emergency,dict) and emergency.get('attempted') is True:
                if emergency.get('ok') is True:self._event('CLOSE','Close darurat S4 terverifikasi terbatas'+suffix)
                else:self._event('INFO','Close darurat S4 belum terverifikasi'+suffix)

    def latest(self):
        with self._lock:
            data=copy.deepcopy(self._latest)
            data['log']=copy.deepcopy(self._events)
        if data['worker_running'] and time.time()-data['updated_at']>max(10,4*self.interval):
            data.update(worker_running=False,engine_attached=False,state='WORKER_TIDAK_MERESPONS')
        return data

    def _engine(self):
        if self.config_path.is_symlink():raise ValueError('KONFIGURASI_RUNTIME_TIDAK_AMAN')
        try:
            with open(self.config_path,encoding='utf-8') as f:config=json.load(f)
        except FileNotFoundError:raise ValueError('MENUNGGU_KONFIGURASI_RISIKO')
        except (json.JSONDecodeError,UnicodeError):raise ValueError('KONFIGURASI_RUNTIME_INVALID')
        if not isinstance(config,dict) or type(config.get('version')) is not int or type(config.get('enabled')) is not bool:
            raise ValueError('KONFIGURASI_RUNTIME_INVALID')
        if config['enabled'] is not True:raise ValueError('RUNTIME_DEMO_NONAKTIF')
        if config['version']==1:
            if set(config)!={'version','enabled','server','login','magic','limits'}:raise ValueError('KONFIGURASI_RUNTIME_INVALID')
            if not isinstance(config['limits'],dict) or set(config['limits'])!={'max_loss_per_order','max_spread_points','estimated_round_trip_cost','max_daily_loss','max_open_positions','max_tick_age_seconds','deviation_points'}:raise ValueError('BATAS_RISIKO_BELUM_LENGKAP')
            if config['limits']['max_spread_points'] is None:raise ValueError('BATAS_RISIKO_BELUM_LENGKAP')
            limits=Limits(**config['limits'])
        elif config['version']==2:
            # Explicit opt-in only; account identity and journal are never
            # created/inferred. This is not entry authorization or a baseline.
            if set(config)!={'version','enabled','server','login','magic'}:raise ValueError('KONFIGURASI_RUNTIME_INVALID')
            account=self.monitor.api.account_info()
            if account is None or (getattr(account,'server',None),str(getattr(account,'login',None)))!=(config['server'],config['login']):raise ValueError('IDENTITAS_AKUN_BERUBAH')
            if type(getattr(account,'trade_mode',None)) is not int or account.trade_mode!=getattr(self.monitor.api,'ACCOUNT_TRADE_MODE_DEMO',None):raise ValueError('BUKAN_AKUN_DEMO')
            currency=getattr(account,'currency',None)
            if currency not in ('USD','IDR'):raise ValueError('MATA_UANG_AKUN_TIDAK_DIDUKUNG')
            limits=Limits(max_loss_per_order='15' if currency=='USD' else '270000',max_spread_points=None,
                estimated_round_trip_cost='0',max_daily_loss='45' if currency=='USD' else '810000',
                max_open_positions=2,max_tick_age_seconds=5,deviation_points=20,
                commission_usd_per_lot='7',position_limit_s4_only=True)
        else:raise ValueError('KONFIGURASI_RUNTIME_INVALID')
        limits.validate()
        if self.journal_path.is_symlink():raise ValueError('JOURNAL_TIDAK_AMAN')
        journal=DemoJournal(self.journal_path,config['server'],config['login'],config['magic'])
        # Opening is explicit and read-only here. Never silently create a journal
        # or infer a trustworthy S4 P&L baseline from a running account.
        # No broker-verified S4 guard is attached; new entries fail closed.
        con=journal._connect();con.rollback();con.close()
        return DemoEngine(self.monitor.api,data_dir=self.monitor.data_dir,journal=journal,limits=limits,enabled=True)

    def run_once(self):
        self._set(worker_running=self._thread is not None and self._thread.is_alive())
        try:
            engine=self._engine()
            with self.monitor.lock:
                self.monitor._connected()
                # Manage owned positions/news first, independent of strategy.
                result=engine.cycle()
                self._record_cycle(result)
                if not result.get('ok'):
                    self._set(engine_attached=True,state=result.get('reason','SIKLUS_GAGAL'))
                    return self.latest()
                if result.get('exits'):
                    self._set(engine_attached=True,state='EXIT_SELESAI_TANPA_ENTRY')
                    return self.latest()
                if self.strategy is None:
                    self._set(engine_attached=True,strategy_attached=False,state='MENUNGGU_LOGIKA_STRATEGI')
                    return self.latest()
                # Strategy interface receives a snapshot and a chart reader;
                # no dynamic file/plugin import or legacy strategy fallback.
                snapshot=self.monitor.status()
                if not snapshot.get('connected'):raise ValueError('DATA_MONITOR_TIDAK_TERSEDIA')
                decision=self.strategy(snapshot,self.monitor.chart)
                if not isinstance(decision,dict) or set(decision)-{'candidate','exit_tickets'}:raise ValueError('KEPUTUSAN_STRATEGI_INVALID')
                candidate=decision.get('candidate')
                if candidate is not None and type(candidate) is not Candidate:raise ValueError('KANDIDAT_STRATEGI_INVALID')
                result=engine.cycle(candidate=candidate,exit_tickets=decision.get('exit_tickets',()))
                self._record_cycle(result,candidate)
                if not result.get('ok'):
                    self._set(engine_attached=True,strategy_attached=True,state=result.get('reason','SIKLUS_GAGAL'))
                else:self._set(engine_attached=True,strategy_attached=True,state='SIKLUS_DEMO_SELESAI')
                return self.latest()
        except ValueError as e:
            self._set(engine_attached=False,state=str(e));return self.latest()
        except Exception:
            self._set(engine_attached=False,state='RUNTIME_GAGAL_TERTUTUP');return self.latest()

    def start(self):
        if self._thread is not None:raise ValueError('WORKER_SUDAH_DIMULAI')
        def loop():
            try:
                while not self._stop.is_set():
                    self.run_once();self._stop.wait(self.interval)
            finally:self._set(worker_running=False,engine_attached=False,state='WORKER_BERHENTI')
        self._thread=threading.Thread(target=loop,daemon=True,name='S4-demo-runtime');self._thread.start()

    def stop(self,timeout=10):
        self._stop.set()
        if self._thread is not None:self._thread.join(timeout)
        return self._thread is None or not self._thread.is_alive()
