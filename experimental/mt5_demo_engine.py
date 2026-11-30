"""EXPERIMENTAL generic MT5 demo engine, used by the optional backend worker.

No trading strategy or old entry logic. Activation requires a valid runtime
configuration, an existing journal and enabled=True from the calling worker. Demo mode checks cannot prevent a terminal account switch
at order_send. Not broker/Windows tested. Never use with a funded terminal.
"""
import os
import time
import threading
import sys
from pathlib import Path
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta
# Support both package import and standalone scripts without installing files.
_program_dir=str(Path(__file__).resolve().parents[1]/'python')
if _program_dir not in sys.path:sys.path.insert(0,_program_dir)
from cc_s4_schedule import DashboardDraft, ScheduleStore, evaluate_pair_controls, evaluate_news_close_warning, _writer_lock, validate, WIB
if __package__:
    from .demo_order_journal import DemoJournal, _snapshot
else:
    from demo_order_journal import DemoJournal, _snapshot

class EmergencyRequired(Exception):
    def __init__(self, ticket, reason):
        self.ticket=ticket;self.reason=reason


def number(value, *, allow_zero=False, signed=False):
    if isinstance(value,bool):raise ValueError('ANGKA_INVALID')
    try:n=Decimal(str(value))
    except (InvalidOperation,ValueError,TypeError):raise ValueError('ANGKA_INVALID')
    if not n.is_finite() or (not signed and n<0) or (not allow_zero and n==0):raise ValueError('ANGKA_INVALID')
    return n


def constant(api,name):
    v=getattr(api,name,None)
    if type(v) is not int:raise ValueError('KONSTANTA_MT5_TIDAK_TERSEDIA')
    return v


@dataclass(frozen=True)
class Candidate:
    signal_id:str
    symbol:str
    side:str
    sl:str
    tp:str='0'


@dataclass(frozen=True)
class Limits:
    # Every parameter is mandatory: values here are not a user risk policy.
    max_loss_per_order:str
    max_spread_points:str
    estimated_round_trip_cost:str
    max_daily_loss:str
    max_open_positions:int
    max_tick_age_seconds:int
    deviation_points:int
    # Optional new S4 policy; legacy v1 callers retain their original behavior.
    commission_usd_per_lot:object=None
    position_limit_s4_only:bool=False

    def validate(self):
        loss=number(self.max_loss_per_order);spread=None if self.max_spread_points is None else number(self.max_spread_points,allow_zero=True)
        costs=number(self.estimated_round_trip_cost,allow_zero=True)
        number(self.max_daily_loss)
        if self.commission_usd_per_lot is not None:number(self.commission_usd_per_lot,allow_zero=True)
        if type(self.position_limit_s4_only) is not bool:raise ValueError('BATAS_POSISI_INVALID')
        if type(self.max_open_positions) is not int or not 1<=self.max_open_positions<=100:raise ValueError('BATAS_POSISI_INVALID')
        if type(self.max_tick_age_seconds) is not int or not 1<=self.max_tick_age_seconds<=60:raise ValueError('BATAS_TICK_INVALID')
        if type(self.deviation_points) is not int or not 0<=self.deviation_points<=10000:raise ValueError('DEVIASI_INVALID')
        return loss,spread,costs


def news_close_due(*,symbol,settings,schedule,now,symbol_info,opened_at):
    """Detect current or missed T−30 close; require complete calendar coverage.

    Not proof of ownership or permission. Pair OFF is intentionally excluded by
    the policy the user chose. Missing historical coverage is UNKNOWN.
    """
    warning=evaluate_news_close_warning(symbol=symbol,settings=settings,schedule=schedule,now=now,symbol_info=symbol_info)
    if warning in ('PAIR_OFF','TIDAK_DIKETAHUI'):return warning
    # A currently confirmed close window remains actionable even when older
    # calendar coverage is insufficient; unknown history must not block it.
    if warning=='TUTUP_NEWS_PERLU_DITANGANI':return warning
    try:
        opened=number(opened_at);current=number(now)
        if opened>current:raise ValueError('WAKTU_POSISI_INVALID')
        n=validate(schedule['data'])['news']
        start=Decimal(str(datetime.strptime(n['start'],'%Y-%m-%d').replace(tzinfo=WIB).timestamp()))
        if start>opened-Decimal(1800):raise ValueError('CAKUPAN_NEWS_HISTORI_KURANG')
        currencies={str(symbol_info.currency_base).upper(),str(symbol_info.currency_profit).upper()}
        for ev in n['events']:
            stamp=Decimal(str(datetime.strptime(ev['date']+' '+ev['time'],'%Y-%m-%d %H:%M').replace(tzinfo=WIB).timestamp()))
            if ev['currency'] in currencies and current>=stamp-1800 and opened<stamp+1800:
                return 'TUTUP_NEWS_PERLU_DITANGANI'
        return 'TIDAK_ADA_NEWS_TUTUP'
    except Exception:return 'TIDAK_DIKETAHUI'


class DemoEngine:
    """Experimental gateway, disabled by default; activated only by a caller.

    External terminal processes can still race account/config/position reads.
    No verified daily baseline, unknown-result recovery or broker-tested safety exists.
    """
    def __init__(self, api, *, data_dir, journal, limits, enabled=False, s4_daily_guard=None):
        if type(journal) is not DemoJournal or type(limits) is not Limits:raise TypeError('JOURNAL_ATAU_LIMIT_INVALID')
        limits.validate()
        self.api=api;self.data_dir=os.path.abspath(data_dir);self.journal=journal;self.limits=limits
        self.enabled=enabled is True;self.s4_daily_guard=s4_daily_guard;self._lock=threading.RLock()

    def _paths(self):
        return os.path.join(self.data_dir,'dashboard_draft.json'),os.path.join(self.data_dir,'s4_schedule.json')

    def _settings(self):
        cfg,sched=self._paths()
        d=DashboardDraft(cfg)
        return {'error':False,'data':d.snapshot()},ScheduleStore(sched).snapshot()

    def _gate(self):
        if not self.enabled:raise ValueError('ENGINE_NONAKTIF')

    def _state(self):
        a=self.api;term=a.terminal_info();acc=a.account_info()
        if term is None or acc is None or getattr(term,'connected',None) is not True:raise ValueError('TERMINAL_TIDAK_TERSEDIA')
        if getattr(term,'trade_allowed',None) is not True or getattr(term,'tradeapi_disabled',None) is not False or getattr(acc,'trade_allowed',None) is not True or getattr(acc,'trade_expert',None) is not True:raise ValueError('TRADING_TIDAK_DIIZINKAN')
        if type(getattr(acc,'trade_mode',None)) is not int or acc.trade_mode!=constant(a,'ACCOUNT_TRADE_MODE_DEMO'):raise ValueError('BUKAN_AKUN_DEMO')
        if type(getattr(acc,'margin_mode',None)) is not int or acc.margin_mode!=constant(a,'ACCOUNT_MARGIN_MODE_RETAIL_HEDGING'):raise ValueError('AKUN_BUKAN_HEDGING')
        if (getattr(acc,'server',None),str(getattr(acc,'login',None)))!=self.journal.identity[:2]:raise ValueError('IDENTITAS_AKUN_BERUBAH')
        if not isinstance(getattr(acc,'currency',None),str) or not acc.currency:raise ValueError('MATA_UANG_AKUN_INVALID')
        number(getattr(acc,'equity',None));number(getattr(acc,'margin_free',None),allow_zero=True)
        positions=a.positions_get();pending=a.orders_get()
        if positions is None or pending is None:raise ValueError('POSISI_ATAU_ORDER_TIDAK_TERSEDIA')
        rows=[]
        for p in positions:
            row={'ticket':getattr(p,'ticket',None),'identifier':getattr(p,'identifier',None),
                 'symbol':getattr(p,'symbol',None),'magic':getattr(p,'magic',None),
                 'type':getattr(p,'type',None),'opened_at':str(number(getattr(p,'time',None))),
                 'volume':str(number(getattr(p,'volume',None))),
                 'sl':str(number(getattr(p,'sl',None),allow_zero=True)),
                 'tp':str(number(getattr(p,'tp',None),allow_zero=True))}
            if type(row['type']) is not int or number(row['opened_at'])>number(time.time())+2:raise ValueError('POSISI_INVALID')
            rows.append(row)
        _snapshot(rows);rows.sort(key=lambda x:x['ticket'])
        pend=[]
        for p in pending:
            ticket=getattr(p,'ticket',None);sym=getattr(p,'symbol',None)
            if type(ticket) is not int or ticket<=0 or not isinstance(sym,str) or not sym:raise ValueError('PENDING_INVALID')
            pend.append((ticket,sym))
        pend.sort()
        last=a.account_info();term2=a.terminal_info()
        keys=('server','login','currency','trade_mode','margin_mode')
        if last is None or term2 is None or getattr(term2,'connected',None) is not True or any(getattr(last,k,None)!=getattr(acc,k,None) for k in keys):raise ValueError('IDENTITAS_AKUN_BERUBAH')
        return acc,rows,pend

    def _tick(self,symbol, *, for_exit=False):
        a=self.api;si=a.symbol_info(symbol);tick=a.symbol_info_tick(symbol)
        if si is None or tick is None:raise ValueError('SIMBOL_ATAU_TICK_TIDAK_TERSEDIA')
        trade_mode=getattr(si,'trade_mode',None)
        allowed_modes={constant(a,'SYMBOL_TRADE_MODE_FULL')}
        if for_exit:allowed_modes.add(constant(a,'SYMBOL_TRADE_MODE_CLOSEONLY'))
        if type(trade_mode) is not int or trade_mode not in allowed_modes:raise ValueError('MODE_SIMBOL_TIDAK_DIIZINKAN')
        bid=number(getattr(tick,'bid',None));ask=number(getattr(tick,'ask',None));ts=number(getattr(tick,'time',None));now=number(time.time())
        if bid>ask or not Decimal('-2')<=now-ts<=Decimal(self.limits.max_tick_age_seconds):raise ValueError('TICK_TIDAK_MUTAKHIR')
        point=number(getattr(si,'point',None));step=number(getattr(si,'trade_tick_size',None))
        stops=number(getattr(si,'trade_stops_level',None),allow_zero=True)
        number(getattr(si,'trade_freeze_level',None),allow_zero=True)
        if not for_exit and self.limits.max_spread_points is not None and (ask-bid)/point>number(self.limits.max_spread_points,allow_zero=True):raise ValueError('SPREAD_TERLALU_BESAR')
        return si,bid,ask,point,step,stops

    def set_daily_reference(self, day, opening_equity):
        """Old account-equity baseline cannot represent S4 P&L; never use it."""
        raise ValueError('REFERENSI_EQUITY_BUKAN_PNL_S4')

    def _daily_guard(self,acc):
        # No account-equity fallback. The default released worker has no S4
        # collector: it must block new orders until one can be verified.
        guard=self.s4_daily_guard
        if guard is None or not callable(getattr(guard,'check',None)):
            raise ValueError('GUARD_PNL_S4_BELUM_TERSEDIA')
        # Exact fixed user threshold, independent of account equity. A caller
        # cannot silently substitute a different daily limit.
        currency=getattr(acc,'currency',None)
        if currency=='IDR':expected=Decimal('810000')
        elif currency=='USD':expected=Decimal('45')
        else:raise ValueError('MATA_UANG_AKUN_TIDAK_DIDUKUNG')
        if number(self.limits.max_daily_loss)!=expected:raise ValueError('BATAS_HARIAN_S4_TIDAK_SESUAI')
        result=guard.check(account=acc,journal_identity=self.journal.identity,now=time.time())
        if not isinstance(result,dict) or result.get('allow_entry') is not True or result.get('loss_latched') is not False:
            raise ValueError('GUARD_PNL_S4_TIDAK_VALID')

    def _send_request_check(self,req):
        # No silent fallback to IOC: this prototype requires full-fill FOK.
        req['type_filling']=constant(self.api,'ORDER_FILLING_FOK')
        checked=self.api.order_check(req)
        if checked is None or type(getattr(checked,'retcode',None)) is not int or checked.retcode!=0:raise ValueError('ORDER_CHECK_DITOLAK')
        return req

    def _final(self,acc,rows,pend):
        latest,new_rows,new_pend=self._state()
        if any(getattr(latest,k,None)!=getattr(acc,k,None) for k in ('server','login','currency','trade_mode','margin_mode')) or new_rows!=rows or new_pend!=pend:raise ValueError('AKUN_POSISI_ATAU_ORDER_BERUBAH')
        return latest

    @staticmethod
    def _error(e,attempted=False):
        return {'ok':False,'attempted':attempted,'allow_live':False,'reason':str(e) if isinstance(e,ValueError) else 'HASIL_MT5_MUNGKIN_TIDAK_PASTI'}

    def enter(self,candidate):
        attempted=False
        try:
            self._gate()
            if type(candidate) is not Candidate or not isinstance(candidate.signal_id,str) or not 0<len(candidate.signal_id)<=256 or candidate.side not in ('BUY','SELL') or not isinstance(candidate.symbol,str):raise ValueError('KANDIDAT_INVALID')
            cfgpath,schedpath=self._paths()
            with self._lock,_writer_lock(os.path.join(self.data_dir,'s4_mt5_demo_single_instance')),_writer_lock(cfgpath),_writer_lock(schedpath):
                a=self.api;acc,rows,pend=self._state();si,bid,ask,point,step,stops=self._tick(candidate.symbol)
                settings,schedule=self._settings()
                control=evaluate_pair_controls(symbol=candidate.symbol,settings=settings,schedule=schedule,now=time.time(),symbol_info=si)
                if not control['config_ready']:raise ValueError(control['reason'])
                if any(p['magic']==self.journal.identity[2] and number(p['sl'],allow_zero=True)==0 for p in rows):raise ValueError('POSISI_S4_TANPA_SL')
                if any(p['symbol'].upper()==candidate.symbol.upper() for p in rows):raise ValueError('PAIR_SUDAH_MEMILIKI_POSISI')
                if any(sym.upper()==candidate.symbol.upper() for _,sym in pend):raise ValueError('PAIR_MEMILIKI_PENDING_ORDER')
                count=sum(p['magic']==self.journal.identity[2] for p in rows) if self.limits.position_limit_s4_only else len(rows)
                if count>=self.limits.max_open_positions:raise ValueError('BATAS_POSISI_TERCAPAI')
                self._daily_guard(acc)
                volume=number(control['lot']);sl=number(candidate.sl);tp=number(candidate.tp,allow_zero=True)
                if sl%step!=0 or (tp and tp%step!=0):raise ValueError('SL_TP_TIDAK_SESUAI_TICK_SIZE')
                if candidate.side=='BUY':
                    kind=constant(a,'ORDER_TYPE_BUY');price=ask
                    if sl>=bid or bid-sl<stops*point or (tp and (tp<=bid or tp-bid<stops*point)):raise ValueError('SL_TP_TIDAK_VALID')
                else:
                    kind=constant(a,'ORDER_TYPE_SELL');price=bid
                    if sl<=ask or sl-ask<stops*point or (tp and (tp>=ask or ask-tp<stops*point)):raise ValueError('SL_TP_TIDAK_VALID')
                risk_limit,_,cost=self.limits.validate()
                if self.limits.commission_usd_per_lot is not None:
                    if acc.currency not in ('USD','IDR'):raise ValueError('MATA_UANG_AKUN_TIDAK_DIDUKUNG')
                    cost=number(self.limits.commission_usd_per_lot,allow_zero=True)*volume
                    if acc.currency=='IDR':cost*=Decimal('18000')
                pnl=number(a.order_calc_profit(kind,candidate.symbol,float(volume),float(price),float(sl)),signed=True)
                if pnl>=0 or -pnl+cost>risk_limit:raise ValueError('RISIKO_SL_MELEBIHI_BATAS')
                margin=number(a.order_calc_margin(kind,candidate.symbol,float(volume),float(price)),allow_zero=True)
                if margin>number(acc.margin_free,allow_zero=True):raise ValueError('MARGIN_TIDAK_CUKUP')
                req={'action':constant(a,'TRADE_ACTION_DEAL'),'symbol':candidate.symbol,'volume':float(volume),'type':kind,
                     'price':float(price),'sl':float(sl),'tp':float(tp),'deviation':self.limits.deviation_points,
                     'magic':self.journal.identity[2],'comment':'S4 DEMO','type_time':constant(a,'ORDER_TIME_GTC')}
                self._send_request_check(req);self._final(acc,rows,pend)
                reserved=self.journal.reserve(candidate.signal_id,candidate.symbol,rows)
                if not reserved['ok']:raise ValueError(reserved['reason'])
                mark=self.journal.mark_attempted(candidate.signal_id)
                if not mark['ok']:raise ValueError(mark['reason'])
                self._final(acc,rows,pend)
                # Price/spec are read again; any change aborts conservatively.
                si2,bid2,ask2,point2,step2,stops2=self._tick(candidate.symbol)
                if (bid2,ask2,point2,step2,stops2)!=(bid,ask,point,step,stops):raise ValueError('HARGA_ATAU_SPESIFIKASI_BERUBAH')
                # News/weekend and lot must be recomputed at the final time.
                final_controls=evaluate_pair_controls(symbol=candidate.symbol,settings=settings,schedule=schedule,now=time.time(),symbol_info=si2)
                if not final_controls['config_ready'] or number(final_controls.get('lot'))!=volume:raise ValueError('FILTER_AKHIR_TIDAK_LULUS')
                if (getattr(si2,'currency_base',None),getattr(si2,'currency_profit',None))!=(getattr(si,'currency_base',None),getattr(si,'currency_profit',None)):raise ValueError('MATA_UANG_SIMBOL_BERUBAH')
                latest=self._final(acc,rows,pend)
                self._daily_guard(latest)
                margin2=number(a.order_calc_margin(kind,candidate.symbol,float(volume),float(price)),allow_zero=True)
                if margin2>number(latest.margin_free,allow_zero=True):raise ValueError('MARGIN_TIDAK_CUKUP')
                attempted=True;result=a.order_send(req)
                if result is None or type(getattr(result,'retcode',None)) is not int or result.retcode!=constant(a,'TRADE_RETCODE_DONE'):raise ValueError('HASIL_ORDER_TIDAK_PASTI')
                deal=getattr(result,'deal',None)
                if type(deal) is not int or deal<=0:raise ValueError('DEAL_TIDAK_TERVERIFIKASI')
                history=a.history_deals_get(ticket=deal)
                if history is None or len(history)!=1:raise ValueError('DEAL_TIDAK_TERVERIFIKASI')
                d=history[0];position_id=getattr(d,'position_id',None)
                if (type(position_id) is not int or position_id<=0 or getattr(d,'symbol',None)!=candidate.symbol or getattr(d,'magic',None)!=req['magic'] or getattr(d,'type',None)!=kind or getattr(d,'entry',None)!=constant(a,'DEAL_ENTRY_IN') or number(getattr(d,'volume',None))!=volume):raise ValueError('DEAL_TIDAK_TERVERIFIKASI')
                acc2,after,_=self._state()
                if any(getattr(acc2,k,None)!=getattr(acc,k,None) for k in ('server','login','currency','trade_mode','margin_mode')):raise ValueError('AKUN_BERUBAH_SETELAH_ORDER')
                matched=[p for p in after if p['identifier']==position_id]
                if len(matched)!=1:raise ValueError('POSISI_TIDAK_TERVERIFIKASI')
                p=matched[0]
                if (p['ticket'] in {x['ticket'] for x in rows} or p['symbol']!=candidate.symbol or p['magic']!=req['magic'] or p['type']!=kind or number(p['volume'])!=volume):raise ValueError('IDENTITAS_POSISI_TIDAK_TERVERIFIKASI')
                # Deal and ownership are proven before registering the position.
                # A confirmed but unprotected position is journaled as emergency.
                problem=None
                if number(p['sl'],allow_zero=True)!=sl or number(p['tp'],allow_zero=True)!=tp:
                    problem='SL_ATAU_TP_TIDAK_TERVERIFIKASI'
                else:
                    try:
                        raw=a.positions_get(ticket=p['ticket'])
                        if raw is None or len(raw)!=1:raise ValueError('POSISI_TIDAK_TERVERIFIKASI')
                        fill=number(getattr(raw[0],'price_open',None))
                        actual=number(a.order_calc_profit(kind,candidate.symbol,float(volume),float(fill),float(sl)),signed=True)
                        if actual>=0 or -actual+cost>risk_limit:raise ValueError('RISIKO_SESUDAH_FILL_TIDAK_TERVERIFIKASI')
                    except Exception:problem='RISIKO_SESUDAH_FILL_TIDAK_TERVERIFIKASI'
                recorded=self.journal.confirm_open_demo_checked(candidate.signal_id,p['ticket'],after,position_id=position_id,open_volume=volume,needs_emergency=problem is not None)
                if not recorded['ok']:raise ValueError(recorded['reason'])
                if problem:raise EmergencyRequired(p['ticket'],problem)
                return {'ok':True,'attempted':True,'allow_live':False,'reason':'ENTRY_DEMO_TERVERIFIKASI_TERBATAS','ticket':p['ticket']}
        except EmergencyRequired as e:
            # Locks were released by the context before attempting exit.
            rescue=self.close(e.ticket,reason='EMERGENCY')
            return {'ok':False,'attempted':True,'allow_live':False,'reason':e.reason,'ticket':e.ticket,'emergency_exit':rescue}
        except Exception as e:return self._error(e,attempted)

    def close(self,ticket, *, reason):
        """Close only a journal-owned S4 demo position; never manual positions."""
        attempted=False;con=None
        try:
            self._gate()
            if type(ticket) is not int or ticket<=0 or reason not in ('NEWS','SIGNAL','EMERGENCY'):raise ValueError('EXIT_INVALID')
            cfgpath,schedpath=self._paths()
            with self._lock,_writer_lock(os.path.join(self.data_dir,'s4_mt5_demo_single_instance')),_writer_lock(cfgpath),_writer_lock(schedpath):
                a=self.api;acc,rows,pend=self._state()
                con=self.journal._connect()
                matching=con.execute("SELECT signal,symbol,position_id FROM intents WHERE state='OPEN' AND ticket=?",(ticket,)).fetchall()
                pending=con.execute("SELECT COUNT(*) FROM actions WHERE state='PENDING' AND ticket=?",(ticket,)).fetchone()[0]
                con.rollback();con.close();con=None
                if pending:raise ValueError('AKSI_TICKET_BELUM_TERREKONSILIASI')
                if len(matching)!=1:raise ValueError('KEPEMILIKAN_BELUM_TERVERIFIKASI')
                signal,symbol,position_id=matching[0]
                matches=[p for p in rows if p['ticket']==ticket]
                if len(matches)!=1:raise ValueError('POSISI_TIDAK_DITEMUKAN')
                p=matches[0]
                if p['symbol'].upper()!=symbol or p['identifier']!=position_id or p['magic']!=self.journal.identity[2]:raise ValueError('KEPEMILIKAN_BELUM_TERVERIFIKASI')
                si,bid,ask,point,step,stops=self._tick(p['symbol'],for_exit=True)
                if reason=='NEWS':
                    settings,schedule=self._settings()
                    warning=news_close_due(symbol=p['symbol'],settings=settings,schedule=schedule,now=time.time(),symbol_info=si,opened_at=p['opened_at'])
                    if warning!='TUTUP_NEWS_PERLU_DITANGANI':raise ValueError('NEWS_TIDAK_MEMERLUKAN_CLOSE')
                if p['type']==constant(a,'POSITION_TYPE_BUY'):closing=constant(a,'ORDER_TYPE_SELL');price=bid
                elif p['type']==constant(a,'POSITION_TYPE_SELL'):closing=constant(a,'ORDER_TYPE_BUY');price=ask
                else:raise ValueError('TIPE_POSISI_INVALID')
                volume=number(p['volume'])
                req={'action':constant(a,'TRADE_ACTION_DEAL'),'position':ticket,'symbol':p['symbol'],
                     'volume':float(volume),'type':closing,'price':float(price),'deviation':self.limits.deviation_points,
                     'magic':self.journal.identity[2],'comment':'S4 DEMO CLOSE','type_time':constant(a,'ORDER_TIME_GTC')}
                self._send_request_check(req);self._final(acc,rows,pend)
                action=self.journal.begin_management(signal,ticket,'CLOSE',rows)
                if not action['ok']:raise ValueError(action['reason'])
                self._final(acc,rows,pend)
                si2,bid2,ask2,_,_,_=self._tick(p['symbol'],for_exit=True)
                if (bid,ask)!=(bid2,ask2):raise ValueError('HARGA_CLOSE_BERUBAH')
                if reason=='NEWS' and news_close_due(symbol=p['symbol'],settings=settings,schedule=schedule,now=time.time(),symbol_info=si2,opened_at=p['opened_at'])!='TUTUP_NEWS_PERLU_DITANGANI':raise ValueError('NEWS_AKHIR_TIDAK_MEMERLUKAN_CLOSE')
                attempted=True;result=a.order_send(req)
                if result is None or type(getattr(result,'retcode',None)) is not int or result.retcode!=constant(a,'TRADE_RETCODE_DONE'):raise ValueError('HASIL_CLOSE_TIDAK_PASTI')
                deal=getattr(result,'deal',None)
                if type(deal) is not int or deal<=0:raise ValueError('DEAL_CLOSE_TIDAK_TERVERIFIKASI')
                history=a.history_deals_get(ticket=deal)
                if history is None or len(history)!=1:raise ValueError('DEAL_CLOSE_TIDAK_TERVERIFIKASI')
                d=history[0]
                if (getattr(d,'position_id',None)!=position_id or getattr(d,'symbol',None)!=p['symbol'] or getattr(d,'magic',None)!=self.journal.identity[2] or getattr(d,'type',None)!=closing or getattr(d,'entry',None)!=constant(a,'DEAL_ENTRY_OUT') or number(getattr(d,'volume',None))!=volume):raise ValueError('DEAL_CLOSE_TIDAK_TERVERIFIKASI')
                acc2,after,_=self._state()
                if any(getattr(acc2,k,None)!=getattr(acc,k,None) for k in ('server','login','currency','trade_mode','margin_mode')) or any(x['ticket']==ticket or x['identifier']==position_id for x in after):raise ValueError('CLOSE_TIDAK_TERVERIFIKASI')
                done=self.journal.confirm_management_demo_checked(action['action_id'],after)
                if not done['ok']:raise ValueError(done['reason'])
                return {'ok':True,'attempted':True,'allow_live':False,'reason':'CLOSE_DEMO_TERVERIFIKASI_TERBATAS','ticket':ticket}
        except Exception as e:return self._error(e,attempted)
        finally:
            if con:con.rollback();con.close()

    def cycle(self, *, candidate=None, exit_tickets=()):
        """Manage explicit/news exit before at most one candidate; not a strategy."""
        out={'ok':False,'allow_live':False,'exits':[],'entry':None,'reason':'SIKLUS_DEMO_NONAKTIF'}
        con=None
        try:
            self._gate()
            if not isinstance(exit_tickets,(tuple,list)) or any(type(t) is not int or t<=0 for t in exit_tickets) or len(exit_tickets)!=len(set(exit_tickets)):raise ValueError('EXIT_INVALID')
            acc,rows,pend=self._state()
            try:settings,schedule=self._settings()
            except Exception:settings,schedule={'error':True,'data':{}},{'error':True}
            con=self.journal._connect()
            owned=con.execute("SELECT symbol,ticket,position_id,needs_emergency FROM intents WHERE state='OPEN' ORDER BY ticket").fetchall()
            con.rollback();con.close();con=None
            owned_tickets={t for _,t,_,_ in owned}
            if any(t not in owned_tickets for t in exit_tickets):raise ValueError('KEPEMILIKAN_BELUM_TERVERIFIKASI')
            unknown_news=False
            for sym,ticket,identifier,emergency in owned:
                found=[p for p in rows if p['ticket']==ticket and p['identifier']==identifier and p['symbol'].upper()==sym and p['magic']==self.journal.identity[2]]
                if len(found)!=1:raise ValueError('POSISI_S4_BELUM_TERREKONSILIASI')
                info=self.api.symbol_info(found[0]['symbol'])
                warning=news_close_due(symbol=found[0]['symbol'],settings=settings,schedule=schedule,now=time.time(),symbol_info=info,opened_at=found[0]['opened_at'])
                if emergency or number(found[0]['sl'],allow_zero=True)==0:reason='EMERGENCY'
                elif ticket in exit_tickets:reason='SIGNAL'
                elif warning=='TUTUP_NEWS_PERLU_DITANGANI':reason='NEWS'
                else:
                    if warning=='TIDAK_DIKETAHUI':unknown_news=True
                    continue
                res=self.close(ticket,reason=reason);out['exits'].append(res)
                if not res['ok']:raise ValueError('EXIT_BELUM_SELESAI')
            if unknown_news:raise ValueError('STATUS_NEWS_TIDAK_DIKETAHUI')
            if out['exits']:
                out.update(ok=True,reason='EXIT_SELESAI_TANPA_ENTRY');return out
            # Monitor the daily threshold even when there is no candidate.
            # Exit actions above are never prevented by the daily entry limit.
            self._daily_guard(acc)
            if candidate is not None:
                res=self.enter(candidate);out['entry']=res
                if not res['ok']:raise ValueError(res['reason'])
            out.update(ok=True,reason='SIKLUS_DEMO_SELESAI_TERBATAS');return out
        except Exception as e:
            out['reason']=str(e) if isinstance(e,ValueError) else 'SIKLUS_DEMO_GAGAL_TERTUTUP'
            return out
        finally:
            if con:con.rollback();con.close()


class DemoWorker:
    """Optional polling shell. No signal provider is installed by default."""
    def __init__(self,engine, *, interval=2.0, provider=None):
        if type(engine) is not DemoEngine or not 0.5<=float(interval)<=60:raise ValueError('WORKER_INVALID')
        self.engine=engine;self.interval=float(interval);self.provider=provider
        self.stop_event=threading.Event();self.thread=None;self.latest=None

    def start(self):
        self.engine._gate()
        if self.thread is not None:raise ValueError('WORKER_SUDAH_DIMULAI')
        def loop():
            while not self.stop_event.is_set():
                try:
                    # Always manage urgent news before consulting any plugin.
                    self.latest=self.engine.cycle()
                    if self.latest.get('ok') and not self.latest.get('exits') and self.provider is not None:
                        data=self.provider()
                        if not isinstance(data,dict) or set(data)-{'candidate','exit_tickets'}:raise ValueError('SUMBER_SINYAL_INVALID')
                        self.latest=self.engine.cycle(candidate=data.get('candidate'),exit_tickets=data.get('exit_tickets',()))
                except Exception:self.latest={'ok':False,'reason':'WORKER_GAGAL_TERTUTUP','allow_live':False}
                self.stop_event.wait(self.interval)
        self.thread=threading.Thread(target=loop,daemon=True,name='S4-demo-experimental');self.thread.start()

    def stop(self,timeout=10):
        self.stop_event.set()
        if self.thread:self.thread.join(timeout)
        return self.thread is None or not self.thread.is_alive()
