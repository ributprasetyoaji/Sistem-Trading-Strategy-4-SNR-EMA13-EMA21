"""In-memory MT5-style execution experiment; cannot access a real terminal.

Only the exact local FakeMT5 class is accepted. This tests order state and crash
handling before implementing an MT5 demo adapter; it is NOT real broker trading.
"""
import copy
import threading
from decimal import Decimal
from types import SimpleNamespace
from cc_s4_mt5_shadow_cycle import inspect_shadow_cycle
from cc_s4_mt5_snapshot import read_demo_snapshot
from cc_s4_mt5_order_dryrun import inspect_order_demo
from cc_s4_schedule_guard import prepare_schedule,inspect_guards
from cc_s4_stop_planning import trailing_sl_plan


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO=0;ACCOUNT_MARGIN_MODE_RETAIL_HEDGING=2;SYMBOL_TRADE_MODE_FULL=4
    ORDER_TYPE_BUY=0;ORDER_TYPE_SELL=1;TRADE_ACTION_DEAL=1;ORDER_TIME_GTC=0
    ORDER_FILLING_IOC=1;ORDER_FILLING_FOK=0;ORDER_FILLING_RETURN=2
    TRADE_RETCODE_DONE=10009
    TIMEFRAME_H1=16385;TIMEFRAME_M5=5;TIMEFRAME_M1=1
    def __init__(self, bars, now):
        self.account=SimpleNamespace(login=123,server='Fake-Demo',currency='USD',equity=277.78,margin_free=250,trade_mode=0,margin_mode=2,trade_allowed=True,trade_expert=True)
        self.terminal=SimpleNamespace(connected=True,trade_allowed=True,tradeapi_disabled=False)
        self.info=SimpleNamespace(trade_mode=4,volume_min=.01,volume_max=100,volume_step=.01,trade_tick_size=.01,trade_tick_value_loss=1,point=.01,trade_stops_level=10,trade_freeze_level=0)
        self.tick=SimpleNamespace(bid=2000.,ask=2000.2,time=now)
        self._bars=copy.deepcopy(bars);self._positions=[];self._orders=[];self._next=1
        self.behavior='done';self.send_count=0;self._lock=threading.RLock()
    def terminal_info(self):return copy.copy(self.terminal)
    def account_info(self):return copy.copy(self.account)
    def positions_get(self):return tuple(copy.deepcopy(self._positions))
    def orders_get(self):return tuple(copy.deepcopy(self._orders))
    def symbol_info(self,symbol):return copy.copy(self.info)
    def symbol_info_tick(self,symbol):return copy.copy(self.tick)
    def copy_rates_from_pos(self,symbol,timeframe,offset,count):return copy.deepcopy(self._bars[timeframe])
    def order_calc_profit(self,kind,symbol,volume,price,stop):
        return -abs(Decimal(str(price))-Decimal(str(stop)))*Decimal(str(volume))*100
    def order_calc_margin(self,kind,symbol,volume,price):return 20
    def order_check(self,request):return SimpleNamespace(retcode=0)
    def seed_manual(self,symbol):
        p=SimpleNamespace(ticket=self._next,identifier=self._next,symbol=symbol,magic=0,type=0,volume=.01,sl=1800.,tp=0.)
        self._next+=1;self._positions.append(p);return p.ticket
    def _simulate_send(self,request):
        """Pure in-memory mutation; only callable on the internal fake instance."""
        self.send_count+=1
        if self.behavior=='reject':return SimpleNamespace(retcode=10006,order=0)
        ticket=self._next;self._next+=1
        sl=0.0 if self.behavior=='missing_sl' else request['sl']
        volume=request['volume']/2 if self.behavior=='partial' else request['volume']
        p=SimpleNamespace(ticket=ticket,identifier=ticket,symbol=request['symbol'],magic=request['magic'],
            type=request['type'],volume=volume,sl=sl,tp=request['tp'],price_open=request['price'],profit=0.,time=self.tick.time)
        self._positions.append(p)
        if self.behavior=='timeout_after_fill':raise TimeoutError('Hasil fake tidak diketahui')
        if self.behavior=='return_none':return None
        return SimpleNamespace(retcode=self.TRADE_RETCODE_DONE,order=ticket)

    def _close_fake(self,ticket):
        before=len(self._positions);self._positions=[p for p in self._positions if p.ticket!=ticket]
        return len(self._positions)==before-1
    def _modify_fake(self,ticket,sl):
        for p in self._positions:
            if p.ticket==ticket:p.sl=float(sl);return True
        return False


def _manage_fake(mt5,now,pairs,schedule_snapshot,journal,out):
    """Only manages locally journaled matching fake tickets; no real MT5 path."""
    snap=read_demo_snapshot(mt5)
    if not snap['ok'] or journal.identity[:2]!=(snap['account']['server'],snap['account']['login']):
        raise ValueError('SNAPSHOT_FAKE_TIDAK_VALID')
    con=journal._connect()
    try:rows=con.execute("SELECT signal,symbol,ticket FROM intents WHERE state='OPEN'").fetchall()
    finally:con.rollback();con.close()
    configs={p['symbol'].upper():p for p in pairs if isinstance(p,dict) and isinstance(p.get('symbol'),str)}
    for signal,symbol,ticket in rows:
        matches=[p for p in mt5.positions_get() if p.ticket==ticket]
        if len(matches)!=1 or matches[0].magic!=journal.identity[2] or matches[0].symbol.upper()!=symbol:
            raise ValueError('POSISI_FAKE_BELUM_TERREKONSILIASI')
        p=matches[0];cfg=configs.get(symbol)
        if not cfg:continue
        prepared=prepare_schedule(schedule_snapshot,p.symbol,cfg.get('currencies'),news_coverage_confirmed=True)
        guard=inspect_guards(prepared,now,position_opened_at=p.time)
        if guard['close_s4_affected']:
            action=journal.begin_management(signal,ticket,'CLOSE',snap['positions'])
            if not action['ok']:raise ValueError(action['reason'])
            if not mt5._close_fake(ticket):raise ValueError('CLOSE_FAKE_GAGAL')
            after=read_demo_snapshot(mt5)
            if not after['ok'] or not journal.confirm_management_fake(action['action_id'],after['positions'])['ok']:
                raise ValueError('CLOSE_FAKE_BELUM_TERREKONSILIASI')
            out['closed_news_fake'].append(ticket);snap=after
            continue
        si=mt5.symbol_info(p.symbol);tick=mt5.symbol_info_tick(p.symbol)
        plan=trailing_sl_plan(currency=snap['account']['currency'],side='BUY' if p.type==mt5.ORDER_TYPE_BUY else 'SELL',
            lot=p.volume,lot_min=si.volume_min,lot_max=si.volume_max,lot_step=si.volume_step,
            tick_size=si.trade_tick_size,tick_value=si.trade_tick_value_loss,bid=tick.bid,ask=tick.ask,
            point=si.point,stops_points=si.trade_stops_level,freeze_points=si.trade_freeze_level,
            cost_estimate=cfg.get('cost_estimate'),entry=p.price_open,existing_sl=p.sl,floating_profit=p.profit)
        if plan['ok'] and plan['modify']:
            side='BUY' if p.type==mt5.ORDER_TYPE_BUY else 'SELL'
            action=journal.begin_management(signal,ticket,'TRAIL',snap['positions'],side=side,old_sl=p.sl,target_sl=plan['sl'])
            if not action['ok']:raise ValueError(action['reason'])
            if not mt5._modify_fake(ticket,plan['sl']):raise ValueError('TRAIL_FAKE_GAGAL')
            after=read_demo_snapshot(mt5)
            if not after['ok']:raise ValueError('TRAIL_FAKE_BELUM_TERREKONSILIASI')
            full=[{'ticket':x.ticket,'identifier':x.identifier,'symbol':x.symbol,'magic':x.magic,'sl':x.sl} for x in mt5.positions_get()]
            if not journal.confirm_management_fake(action['action_id'],full)['ok']:
                raise ValueError('TRAIL_FAKE_BELUM_TERREKONSILIASI')
            out['trailed_fake'].append(ticket);snap=after


def execute_fake_cycle(mt5, *, now, pairs, schedule_snapshot, lot_snapshot, ledger, journal):
    """Exercise the execution state machine against the exact fake class only."""
    if type(mt5) is not FakeMT5:
        raise TypeError('HANYA_FAKE_MT5_LOKAL')
    out={'opened_fake':[], 'closed_news_fake':[], 'trailed_fake':[], 'error':None, 'allow_live':False, 'real_order_sent':False}
    try:
        with mt5._lock:
            _manage_fake(mt5,now,pairs,schedule_snapshot,journal,out)
            shadow=inspect_shadow_cycle(mt5,now=now,pairs=pairs,schedule_snapshot=schedule_snapshot,
                                       lot_snapshot=lot_snapshot,ledger=ledger,journal=journal)
            if shadow['error']:
                out['error']=shadow['error'];return out
            if not shadow['candidates']:
                out['blocked']=shadow['blocked'];return out
            # Process one candidate per cycle; a subsequent scan can fill slot 2.
            candidate=shadow['candidates'][0];sym=candidate['symbol']
            cfg=next(c for c in pairs if c['symbol']==sym)
            before=read_demo_snapshot(mt5)
            if not before['ok']:raise ValueError('SNAPSHOT_FAKE_TIDAK_VALID')
            reserved=journal.reserve(candidate['signal_id'],sym,before['positions'])
            if not reserved['ok']:raise ValueError(reserved['reason'])
            # Fresh broker precheck before marking attempted; no silent defaults.
            check=inspect_order_demo(mt5,symbol=sym,side=candidate['signal'],lot=lot_snapshot['lots'][cfg['canonical']],
                cost_estimate=cfg.get('cost_estimate'),magic=journal.identity[2],now=now)
            if not check['ok']:raise ValueError('RESERVASI_FAKE_TERHENTI_'+check['reason'])
            attempted=journal.mark_attempted(candidate['signal_id'])
            if not attempted['ok']:raise ValueError(attempted['reason'])
            try:
                result=mt5._simulate_send(check['request_preview'])
            except Exception:
                raise ValueError('HASIL_ORDER_FAKE_TIDAK_PASTI')
            if result is None or getattr(result,'retcode',None)!=mt5.TRADE_RETCODE_DONE or type(getattr(result,'order',None)) is not int or result.order<=0:
                raise ValueError('HASIL_ORDER_FAKE_BELUM_TERVERIFIKASI')
            matches=[p for p in mt5.positions_get() if p.ticket==result.order]
            req=check['request_preview']
            if len(matches)!=1:raise ValueError('POSISI_FAKE_TIDAK_TERVERIFIKASI')
            p=matches[0]
            if (p.symbol!=sym or p.magic!=req['magic'] or p.type!=req['type'] or
                Decimal(str(p.volume))!=Decimal(str(req['volume'])) or
                Decimal(str(p.sl))!=Decimal(str(req['sl'])) or Decimal(str(p.tp))!=0):
                raise ValueError('POSISI_ATAU_SL_FAKE_TIDAK_TERVERIFIKASI')
            after=read_demo_snapshot(mt5)
            if not after['ok']:raise ValueError('SNAPSHOT_FAKE_TIDAK_VALID')
            confirmed=journal.confirm_open_fake(candidate['signal_id'],p.ticket,after['positions'])
            if not confirmed['ok']:raise ValueError(confirmed['reason'])
            out['opened_fake'].append({'symbol':sym,'ticket':p.ticket,'side':candidate['signal'],'sl':p.sl,'tp':None})
    except Exception as e:
        out['error']=str(e) if isinstance(e,ValueError) else 'EKSEKUSI_FAKE_GAGAL'
    return out
