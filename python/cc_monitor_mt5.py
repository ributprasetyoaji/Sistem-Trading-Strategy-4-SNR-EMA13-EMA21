"""MT5 market/account monitor. No order, trade or position mutation methods.

Uses an already logged-in terminal; never accepts or stores login/password.
No simulation fallback. IPC calls are serialized, failures are not empty data.
"""
import math
import threading
import time
import os
from cc_s4_schedule import DashboardDraft, ScheduleStore, evaluate_pair_controls
from datetime import datetime, timezone

try:
    import MetaTrader5 as MT5
except ImportError:
    MT5 = None

TF = {'M1':'TIMEFRAME_M1','M5':'TIMEFRAME_M5','M15':'TIMEFRAME_M15',
      'M30':'TIMEFRAME_M30','H1':'TIMEFRAME_H1','H4':'TIMEFRAME_H4',
      'D1':'TIMEFRAME_D1','W1':'TIMEFRAME_W1','MN':'TIMEFRAME_MN1'}


class Monitor:
    def __init__(self, api=MT5, path=None, data_dir=None):
        self.api, self.path = api, path
        self.data_dir = data_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
        self.lock = threading.RLock()
        self.started=time.time()
        self.initialized=False
        self._stop=threading.Event()
        self._worker=None
        self._latest_lock=threading.Lock()
        self._latest=None

    def _connected(self):
        if self.api is None:
            raise RuntimeError('Modul MetaTrader5 belum terpasang')
        if not self.initialized:
            ok=self.api.initialize(path=self.path) if self.path else self.api.initialize()
            if not ok: raise RuntimeError('Terminal MT5 tidak tersedia')
            self.initialized=True
        term=self.api.terminal_info();acc=self.api.account_info()
        if term is None or not getattr(term,'connected',False) or acc is None:
            self.api.shutdown()
            self.initialized=False
            raise RuntimeError('MT5 tidak terhubung atau akun belum login')
        return acc

    def status(self):
        with self.lock:
            now=time.time()
            out={'monitor_only':True,'strategy_id':'S4','strategy_empty':True,'version':'4.84-s4-signal-preview',
                 'ts':time.strftime('%Y-%m-%d %H:%M:%S'), 'ts_epoch':now,
                 'ts_wib':time.strftime('%Y-%m-%d %H:%M:%S',time.gmtime(now+25200)),
                 'terminal':'MT5','mode':'OFFLINE','connected':False,'risk':{'trade_on':False},
                 'modules':{'news':True},'metrics':{},'account':{},'positions':[], 'scanner':[],
                 'positions_available':False,'account_available':False,'symbols_available':False,'uptime_min':int((now-self.started)/60)}
            try:
                a=self._connected(); positions=self.api.positions_get()
                if positions is None: raise RuntimeError('Posisi MT5 tidak tersedia')
                # Verify account identity has not changed between calls.
                last=self.api.account_info()
                if last is None or (last.login,last.server)!=(a.login,a.server):
                    raise RuntimeError('Akun MT5 berubah saat pembacaan')
                rows=[]
                for p in positions:
                    rows.append({'ticket':p.ticket,'symbol':p.symbol,
                        'type':'BUY' if p.type==getattr(self.api,'POSITION_TYPE_BUY',0) else 'SELL',
                        'lot':p.volume,'entry':p.price_open,'sl':p.sl,'tp':p.tp,
                        'price':p.price_current,'pl':p.profit,'trailing':False})
                # Read current saved settings on every cycle; never return credentials.
                conf=DashboardDraft(os.path.join(self.data_dir,'dashboard_draft.json'))
                try: settings={'error':False,'data':conf.snapshot()}
                except ValueError:settings={'error':True,'data':{}}
                schedule=ScheduleStore(os.path.join(self.data_dir,'s4_schedule.json')).snapshot()
                symbols=self.api.symbols_get()
                quotes=[]
                if symbols is not None:
                    # Only symbols visible in Market Watch; never mutate it.
                    for item in symbols:
                        if not getattr(item,'visible',False):continue
                        name=getattr(item,'name','')
                        if not name:continue
                        tick=self.api.symbol_info_tick(name)
                        bid=getattr(tick,'bid',None) if tick else None
                        if bid is None or not math.isfinite(float(bid)) or bid<=0:continue
                        tick_time=getattr(tick,'time',0)
                        fresh=isinstance(tick_time,(int,float)) and 0 <= now-tick_time <= 120
                        try: info=self.api.symbol_info(name)
                        except Exception: info=None
                        control=evaluate_pair_controls(symbol=name,settings=settings,schedule=schedule,now=now,symbol_info=info)
                        blockers=['STRATEGI_DAN_EKSEKUSI_BELUM_TERSEDIA']
                        if not fresh:blockers.append('HARGA_LAMA_ATAU_TIDAK_TERSEDIA')
                        if any(str(getattr(p,'symbol','')).upper()==name.upper() for p in positions):
                            blockers.append('SUDAH_ADA_POSISI_PAIR')
                        if getattr(a,'trade_mode',None)==getattr(self.api,'ACCOUNT_TRADE_MODE_REAL',2):
                            blockers.append('LIVE_BELUM_DIIJINKAN')
                        elif getattr(a,'trade_mode',None)!=getattr(self.api,'ACCOUNT_TRADE_MODE_DEMO',0):
                            blockers.append('MODE_AKUN_TIDAK_DIIZINKAN')
                        config=settings.get('data',{}).get('pairs',{}).get(name.upper(),{})
                        # Entry-2 is visible only as a signal preview. No Candidate,
                        # risk authorization, or order is produced by the monitor.
                        preview={'signal':None,'reason':'PAIR_OFF_ATAU_DATA_LAMA','order_allowed':False}
                        if fresh and config.get('enabled') is True:
                            try:
                                from experimental.entry2_rules import evaluate
                                charts=[self.chart(name,tf,500) for tf in ('H1','M5','M1')]
                                if not all(x.get('ok') and x.get('symbol')==name for x in charts):
                                    raise ValueError('DATA_CHART_TIDAK_TERSEDIA')
                                preview=evaluate(symbol=name,h1=charts[0]['ohlc'],m5=charts[1]['ohlc'],m1=charts[2]['ohlc'],now=now)
                            except Exception:
                                preview={'signal':None,'reason':'DATA_CHART_ATAU_MODUL_TIDAK_TERSEDIA','order_allowed':False}
                        quotes.append({'symbol':name,'price':float(bid),'digits':int(item.digits),
                            'spread':getattr(item,'spread',0),'regime':'-','signal':'-','score':0,
                            'trend_pct':0,'status':'MONITOR' if fresh else 'DATA LAMA',
                            'sw':bool(config.get('enabled',False)),'lot':config.get('lot',''), 'controls':control,
                            'entry2_preview':preview,'preliminary_blockers':blockers})
                final=self.api.account_info()
                if final is None or (final.login,final.server)!=(a.login,a.server):
                    raise RuntimeError('Akun MT5 berubah saat pembacaan')
                account_mode=getattr(a,'trade_mode',None)
                if account_mode==getattr(self.api,'ACCOUNT_TRADE_MODE_DEMO',0):mode='DEMO'
                elif account_mode==getattr(self.api,'ACCOUNT_TRADE_MODE_REAL',2):mode='LIVE'
                elif account_mode==getattr(self.api,'ACCOUNT_TRADE_MODE_CONTEST',1):mode='CONTEST'
                else:mode='UNKNOWN'
                out.update(scanner=quotes,symbols_available=symbols is not None,controls_status={'running':True,'power':settings.get('data',{}).get('power',False),
                    'configuration_error':settings.get('error',True),'schedule_error':schedule.get('error',True),
                    'news_confirmed':schedule.get('news_confirmed',False),'entry_implemented':False,
                    'news_close_implemented':False},connected=True,mode=mode,
                    account_available=True,positions_available=True,positions=rows,
                    account={'login':str(a.login),'server':a.server,'currency':a.currency,'name':getattr(a,'name',''),
                             'leverage':getattr(a,'leverage',0)},
                    metrics={'balance':a.balance,'equity':a.equity,'account_currency':a.currency,
                             'floating':sum(float(p.profit) for p in positions),
                             'floating_open':sum(float(p.profit) for p in positions)})
            except Exception as e:
                # No stale/empty data may be represented as live account data.
                out['monitor_error']=str(e) if isinstance(e,RuntimeError) else 'Pembacaan MT5 gagal'
            return out

    def start_background(self, interval=2.0):
        """Keep monitoring/filter evaluation running even without a UI client."""
        if self._worker is not None:return
        def run():
            while not self._stop.is_set():
                try:
                    snap=self.status()
                    with self._latest_lock:self._latest=snap
                except Exception:
                    pass
                self._stop.wait(interval)
        self._worker=threading.Thread(target=run,name='MT5-monitor',daemon=True)
        self._worker.start()

    def latest(self):
        with self._latest_lock:snap=self._latest
        if snap is None:return self.status()
        if time.time()-snap.get('ts_epoch',0)>10:
            out=dict(snap);out.update(engine_stale=True,connected=False,account_available=False,
                                      positions_available=False,symbols_available=False,positions=[],scanner=[],metrics={},account={})
            out['monitor_error']='Monitor tidak merespons; data lama tidak digunakan'
            return out
        return snap

    def chart(self,sym,tf,n):
        with self.lock:
            try:
                a=self._connected()
                if tf not in TF or not isinstance(sym,str) or not sym or len(sym)>128:
                    raise ValueError('Simbol/timeframe tidak valid')
                n=max(10,min(500,int(n)))
                rates=self.api.copy_rates_from_pos(sym,getattr(self.api,TF[tf]),0,n)
                after=self.api.account_info()
                if after is None or (a.login,a.server)!=(after.login,after.server):
                    raise ValueError('Akun berubah')
                if rates is None or len(rates)<2: raise ValueError('Data chart belum tersedia')
                ohlc=[[int(r['time']),float(r['open']),float(r['high']),float(r['low']),float(r['close'])] for r in rates]
                return {'ok':True,'symbol':sym,'tf':tf,'broker_symbol':sym,'source':'MT5','ohlc':ohlc}
            except Exception:
                return {'ok':False,'error':'Data MT5 belum tersedia'}

    def close(self):
        self._stop.set()
        if self._worker is not None and self._worker is not threading.current_thread():self._worker.join(timeout=5)
        with self.lock:
            if self.api is not None and self.initialized:
                self.api.shutdown()
                self.initialized=False
