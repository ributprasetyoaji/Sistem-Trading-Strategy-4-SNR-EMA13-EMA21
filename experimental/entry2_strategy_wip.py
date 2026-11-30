"""Entry-2 candidate provider for controlled integration experiments ONLY.

NOT connected to released runtime. It can emit a Candidate; a caller passing
that Candidate to an enabled engine can send real requests. It does not verify
an S4-specific ledger, manage broker trailing, establish trusted commissions or
prevent account switching at order_send. Do not attach to real broker/terminal.
"""
import time
from .entry2_rules import evaluate, amount
from .entry2_stop_planner import initial_plan
from .mt5_demo_engine import Candidate


class Entry2Strategy:
    def __init__(self,api, *, fee_estimator,max_tick_age_seconds):
        if not callable(fee_estimator) or type(max_tick_age_seconds) is not int or not 1<=max_tick_age_seconds<=60:
            raise ValueError('KONFIGURASI_PROVIDER_INVALID')
        self.api=api;self.fee_estimator=fee_estimator;self.max_tick_age_seconds=max_tick_age_seconds
        self.decisions=[]

    def __call__(self,snapshot,chart):
        self.decisions.clear()
        if not isinstance(snapshot,dict) or snapshot.get('connected') is not True or snapshot.get('mode')!='DEMO' or not callable(chart):
            raise ValueError('SNAPSHOT_DEMO_TIDAK_TERSEDIA')
        acc=snapshot.get('account') or {}; identity=(acc.get('server'),str(acc.get('login')),acc.get('currency'))
        if not identity[0] or not identity[1] or identity[2] not in ('USD','IDR'):raise ValueError('IDENTITAS_AKUN_TIDAK_VALID')
        now=time.time();rows=snapshot.get('scanner')
        if not isinstance(rows,list):raise ValueError('SCANNER_TIDAK_TERSEDIA')
        for row in rows:
            if not isinstance(row,dict) or row.get('sw') is not True or not (row.get('controls') or {}).get('config_ready'):
                continue
            sym=row.get('symbol');lot=row.get('lot')
            if not isinstance(sym,str) or not sym or len(sym)>32:continue
            bars=[chart(sym,tf,500) for tf in ('H1','M5','M1')]
            if not all(isinstance(c,dict) and c.get('ok') is True and c.get('symbol')==sym for c in bars):
                self.decisions.append({'symbol':sym,'signal':None,'reason':'DATA_CHART_TIDAK_TERSEDIA'});continue
            signal=evaluate(symbol=sym,h1=bars[0]['ohlc'],m5=bars[1]['ohlc'],m1=bars[2]['ohlc'],now=now)
            self.decisions.append(signal)
            if not signal['signal']:continue
            try:
                si=self.api.symbol_info(sym);tick=self.api.symbol_info_tick(sym)
                tick_time=amount(getattr(tick,'time',None))
                if not -2<=amount(now)-tick_time<=self.max_tick_age_seconds:raise ValueError('TICK_TIDAK_MUTAKHIR')
                fees=self.fee_estimator(sym,signal['signal'],lot,identity[2])
                if not isinstance(fees,dict) or set(fees)!={'commission','swap_pnl'}:raise ValueError('ESTIMASI_BIAYA_TIDAK_TERSEDIA')
                def profit(side,symbol,volume,entry,stop):
                    code=self.api.ORDER_TYPE_BUY if side=='BUY' else self.api.ORDER_TYPE_SELL
                    return self.api.order_calc_profit(code,symbol,volume,entry,stop)
                plan=initial_plan(side=signal['signal'],symbol=sym,currency=identity[2],volume=lot,
                    bid=tick.bid,ask=tick.ask,tick_size=si.trade_tick_size,point=si.point,stops_points=si.trade_stops_level,
                    estimated_commission=fees['commission'],estimated_swap_pnl=fees['swap_pnl'],calc_profit=profit)
                if not plan['ok']:raise ValueError(plan['reason'])
                final=self.api.account_info()
                if final is None or (getattr(final,'server',None),str(getattr(final,'login',None)),getattr(final,'currency',None))!=identity or getattr(final,'trade_mode',None)!=self.api.ACCOUNT_TRADE_MODE_DEMO:
                    raise ValueError('IDENTITAS_DEMO_BERUBAH')
                return {'candidate':Candidate(signal['signal_id'],sym,signal['signal'],str(plan['sl']),'0')}
            except (ValueError,TypeError,AttributeError,OverflowError):
                # No signal is authorization if any quote, price plan, cost or
                # account evidence is missing. Reason is safe status, not secret.
                signal['reason']='RENCANA_ENTRY_BELUM_TERSEDIA'
                continue
        return {'candidate':None}
