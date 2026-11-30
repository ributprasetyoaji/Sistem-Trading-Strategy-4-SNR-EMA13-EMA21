"""Experimental position manager for an isolated MT5 DEMO terminal.

Default OFF with hard interlock. Not connected to engine/dashboard. Do not use
on a real-money terminal: account switching can race any check and send. Broker
semantics, account, external modifications, fills and SL must be verified in a
controlled demo before enabling. Uncertain results remain journaled and block
new entry; no automatic retry of an uncertain operation on the same position.
"""
import math
import time
import threading
from decimal import Decimal
from cc_s4_mt5_snapshot import read_demo_snapshot
from cc_s4_schedule_guard import prepare_schedule,inspect_guards
from cc_s4_stop_planning import trailing_sl_plan

# Never expose as a dashboard toggle; tests alone monkeypatch this interlock.
MANAGEMENT_DEMO_VERIFIED=False


def _constant(mt5,name):
    v=getattr(mt5,name,None)
    if type(v) is not int:raise ValueError('KONSTANTA_MT5_TIDAK_TERSEDIA')
    return v


def _price(v, zero=False):
    if isinstance(v,bool):raise ValueError('ANGKA_INVALID')
    n=Decimal(str(v))
    if not n.is_finite() or n<0 or (not zero and n==0):raise ValueError('ANGKA_INVALID')
    return n


class ExperimentalDemoManager:
    def __init__(self,mt5,*,enabled=False):
        self.mt5=mt5;self.enabled=enabled is True;self._lock=threading.Lock()

    def manage(self, *, now, ticket, pairs, schedule_snapshot, journal):
        """Manage one journal-owned demo ticket. Never target unknown/manual.

        A CLOSE action is preferred during known news. Pending actions on other
        tickets or an uncertain entry do not prevent a known ticket's urgent
        close; a pending action on this same ticket always blocks retry.
        """
        out={'ok':False,'attempted':False,'reason':'MANAGER_NONAKTIF','allow_live':False}
        if not self.enabled:return out
        if MANAGEMENT_DEMO_VERIFIED is not True:
            out['reason']='MANAJEMEN_MT5_BELUM_SIAP';return out
        con=None
        try:
            with self._lock:
                mt5=self.mt5
                if isinstance(now,bool) or not math.isfinite(float(now)) or abs(time.time()-float(now))>5:raise ValueError('WAKTU_TIDAK_MUTAKHIR')
                if type(ticket) is not int or ticket<=0:raise ValueError('TICKET_INVALID')
                snap=read_demo_snapshot(mt5)
                if not snap['ok'] or journal.identity[:2]!=(snap['account']['server'],snap['account']['login']):
                    raise ValueError('AKUN_DEMO_TIDAK_TERVERIFIKASI')
                con=journal._connect()
                try:
                    rows=con.execute("SELECT signal,symbol,position_id FROM intents WHERE state='OPEN' AND ticket=?",(ticket,)).fetchall()
                    pending=con.execute("SELECT COUNT(*) FROM actions WHERE state='PENDING' AND ticket=?",(ticket,)).fetchone()[0]
                finally:con.rollback();con.close();con=None
                if pending:raise ValueError('AKSI_TICKET_BELUM_TERREKONSILIASI')
                if len(rows)!=1:raise ValueError('KEPEMILIKAN_BELUM_TERVERIFIKASI')
                signal,symbol,position_id=rows[0]
                if type(position_id) is not int or position_id<=0:raise ValueError('POSITION_ID_INVALID')
                if sum(p['ticket']==ticket and p['symbol'].upper()==symbol and p['magic']==journal.identity[2] for p in snap['positions'])!=1:
                    raise ValueError('KEPEMILIKAN_BELUM_TERVERIFIKASI')
                positions=mt5.positions_get()
                if positions is None:raise ValueError('POSISI_TIDAK_TERSEDIA')
                matches=[p for p in positions if getattr(p,'ticket',None)==ticket]
                if len(matches)!=1 or getattr(matches[0],'identifier',None)!=position_id:raise ValueError('POSISI_TIDAK_TERVERIFIKASI')
                p=matches[0];sym=getattr(p,'symbol',None)
                cfgs=[c for c in pairs if isinstance(c,dict) and c.get('symbol')==sym]
                if len(cfgs)!=1 or not isinstance(sym,str) or sym.upper()!=symbol or getattr(p,'magic',None)!=journal.identity[2]:
                    raise ValueError('KEPEMILIKAN_BELUM_TERVERIFIKASI')
                cfg=cfgs[0]
                if getattr(p,'type',None)==_constant(mt5,'POSITION_TYPE_BUY'):
                    side='BUY';closing_type=_constant(mt5,'ORDER_TYPE_SELL')
                elif getattr(p,'type',None)==_constant(mt5,'POSITION_TYPE_SELL'):
                    side='SELL';closing_type=_constant(mt5,'ORDER_TYPE_BUY')
                else:raise ValueError('TIPE_POSISI_INVALID')
                vol=_price(getattr(p,'volume',None));sl=_price(getattr(p,'sl',None));tp=_price(getattr(p,'tp',None),zero=True)
                if tp!=0:raise ValueError('TP_TIDAK_SESUAI')
                tick=mt5.symbol_info_tick(sym);si=mt5.symbol_info(sym)
                if tick is None or si is None:raise ValueError('DATA_MT5_TIDAK_TERSEDIA')
                bid=_price(tick.bid);ask=_price(tick.ask);stamp=_price(tick.time)
                if bid>ask or not Decimal('-2')<=Decimal(str(now))-stamp<=Decimal('15'):raise ValueError('TICK_TIDAK_MUTAKHIR')
                opened_at=_price(getattr(p,'time',None))
                if opened_at>Decimal(str(now)):raise ValueError('WAKTU_POSISI_INVALID')
                prepared=prepare_schedule(schedule_snapshot,sym,cfg.get('currencies'),news_coverage_confirmed=True)
                guard=inspect_guards(prepared,now,position_opened_at=opened_at)
                close=guard['close_s4_affected']
                if close:
                    kind='CLOSE';target=None
                    req={'action':_constant(mt5,'TRADE_ACTION_DEAL'),'position':ticket,'symbol':sym,
                         'volume':float(vol),'type':closing_type,'price':float(bid if side=='BUY' else ask),
                         'deviation':10,'magic':journal.identity[2],'comment':'S4 DEMO NEWS CLOSE',
                         'type_time':_constant(mt5,'ORDER_TIME_GTC')}
                    chosen=None
                    for fill in ('ORDER_FILLING_IOC','ORDER_FILLING_FOK','ORDER_FILLING_RETURN'):
                        mode=getattr(mt5,fill,None)
                        if type(mode) is not int:continue
                        r={**req,'type_filling':mode};check=mt5.order_check(r)
                        if check is not None and type(getattr(check,'retcode',None)) is int and check.retcode==0:
                            chosen=r;break
                    if chosen is None:raise ValueError('CLOSE_ORDER_CHECK_DITOLAK')
                    req=chosen
                else:
                    profit=Decimal(str(getattr(p,'profit',None)))+Decimal(str(getattr(p,'swap',None)))
                    if not profit.is_finite():raise ValueError('PROFIT_TIDAK_VALID')
                    plan=trailing_sl_plan(currency=snap['account']['currency'],side=side,lot=vol,
                        lot_min=si.volume_min,lot_max=si.volume_max,lot_step=si.volume_step,
                        tick_size=si.trade_tick_size,tick_value=si.trade_tick_value_loss,
                        bid=bid,ask=ask,point=si.point,stops_points=si.trade_stops_level,freeze_points=si.trade_freeze_level,
                        cost_estimate=cfg.get('cost_estimate'),entry=p.price_open,existing_sl=sl,floating_profit=profit)
                    if not plan['ok']:raise ValueError(plan['reason'])
                    if not plan['modify']:
                        out.update(ok=True,reason=plan['reason']);return out
                    kind='TRAIL';target=plan['sl']
                    req={'action':_constant(mt5,'TRADE_ACTION_SLTP'),'position':ticket,'symbol':sym,'sl':float(target),'tp':0.0}
                    check=mt5.order_check(req)
                    if check is None or type(getattr(check,'retcode',None)) is not int or check.retcode!=0:
                        raise ValueError('TRAIL_ORDER_CHECK_DITOLAK')
                action=journal.begin_management(signal,ticket,kind,snap['positions'],side=side,old_sl=sl,target_sl=target)
                if not action['ok']:raise ValueError(action['reason'])
                # Snapshot and ownership recheck after persisting pending intent.
                final=read_demo_snapshot(mt5)
                if not final['ok'] or any(final['account'][k]!=snap['account'][k] for k in ('server','login','currency')) or final['positions']!=snap['positions']:
                    raise ValueError('AKUN_ATAU_POSISI_BERUBAH')
                cur=mt5.positions_get(ticket=ticket)
                if cur is None or len(cur)!=1 or getattr(cur[0],'magic',None)!=journal.identity[2] or getattr(cur[0],'symbol',None)!=sym or Decimal(str(getattr(cur[0],'volume',None)))!=vol or Decimal(str(getattr(cur[0],'sl',None)))!=sl or Decimal(str(getattr(cur[0],'tp',None)))!=tp:
                    raise ValueError('POSISI_BERUBAH')
                a=mt5.account_info();term=mt5.terminal_info()
                if (a is None or term is None or getattr(term,'connected',None) is not True or getattr(term,'trade_allowed',None) is not True or getattr(term,'tradeapi_disabled',None) is not False or getattr(a,'trade_allowed',None) is not True or getattr(a,'trade_expert',None) is not True or type(getattr(a,'trade_mode',None)) is not int or a.trade_mode!=_constant(mt5,'ACCOUNT_TRADE_MODE_DEMO') or str(getattr(a,'login',None))!=snap['account']['login'] or getattr(a,'server',None)!=snap['account']['server'] or abs(time.time()-float(now))>5):
                    raise ValueError('IZIN_ATAU_AKUN_BERUBAH')
                out['attempted']=True
                try:r=mt5.order_send(req)
                except Exception:raise ValueError('HASIL_AKSI_TIDAK_PASTI')
                if type(getattr(mt5,'TRADE_RETCODE_DONE',None)) is not int or r is None or type(getattr(r,'retcode',None)) is not int or r.retcode!=mt5.TRADE_RETCODE_DONE:
                    raise ValueError('HASIL_AKSI_TIDAK_PASTI')
                after=read_demo_snapshot(mt5)
                if not after['ok'] or any(after['account'][k]!=snap['account'][k] for k in ('server','login','currency')):
                    raise ValueError('AKUN_BERUBAH_SESUDAH_AKSI')
                raw=mt5.positions_get()
                if raw is None:raise ValueError('POSISI_TIDAK_TERSEDIA')
                if kind=='CLOSE':
                    deal=getattr(r,'deal',None)
                    if type(deal) is not int or deal<=0:raise ValueError('DEAL_CLOSE_TIDAK_TERVERIFIKASI')
                    deals=mt5.history_deals_get(ticket=deal)
                    if deals is None or len(deals)!=1:raise ValueError('DEAL_CLOSE_TIDAK_TERVERIFIKASI')
                    d=deals[0]
                    if (getattr(d,'position_id',None)!=getattr(p,'identifier',None) or getattr(d,'symbol',None)!=sym or getattr(d,'magic',None)!=journal.identity[2] or getattr(d,'type',None)!=closing_type or Decimal(str(getattr(d,'volume',None)))!=vol or any(getattr(x,'ticket',None)==ticket for x in raw)):
                        raise ValueError('CLOSE_TIDAK_TERVERIFIKASI')
                else:
                    m=[x for x in raw if getattr(x,'ticket',None)==ticket]
                    if len(m)!=1 or getattr(m[0],'magic',None)!=journal.identity[2] or getattr(m[0],'symbol',None)!=sym or Decimal(str(getattr(m[0],'volume',None)))!=vol or Decimal(str(getattr(m[0],'sl',None)))!=target or Decimal(str(getattr(m[0],'tp',None)))!=tp:
                        raise ValueError('TRAIL_TIDAK_TERVERIFIKASI')
                complete=[{'ticket':x.ticket,'identifier':x.identifier,'symbol':x.symbol,'magic':x.magic,'sl':x.sl} for x in raw]
                confirmed=journal.confirm_management_demo_checked(action['action_id'],complete)
                if not confirmed['ok']:raise ValueError('JOURNAL_AKSI_TIDAK_TERVERIFIKASI')
                out.update(ok=True,reason=kind+'_DEMO_TERVERIFIKASI_TERBATAS',ticket=ticket)
        except ValueError as e:out['reason']=str(e)
        except Exception:out['reason']='AKSI_ERROR_HASIL_MUNGKIN_TIDAK_PASTI'
        finally:
            if con:con.rollback();con.close()
        return out
