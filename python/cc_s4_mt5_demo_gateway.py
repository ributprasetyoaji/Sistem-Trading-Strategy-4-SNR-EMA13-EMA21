"""Experimental MT5 DEMO order gateway; NOT connected to dashboard/engine.

Default is disabled, with a hardcoded management interlock. Even opting in
does not enable sending until missing protective management is implemented.
The caller must explicitly opt in; this is development
code, not a release. Order result and SL verification are conservative, but
MT5 calls are not atomic with terminal account switching, and no automatic
trailing/news close or recovery from unknown execution is implemented here.
Never use on a real-money terminal or rely on this module for risk protection.
"""
import threading
import time
import math
from decimal import Decimal, InvalidOperation
from cc_s4_mt5_shadow_cycle import inspect_shadow_cycle
from cc_s4_mt5_snapshot import read_demo_snapshot
from cc_s4_mt5_order_dryrun import inspect_order_demo
from cc_s4_schedule_guard import prepare_schedule,inspect_guards
from cc_s4_money import initial_stop_budget

# Hard safety interlock: broker-side news close/trailing/reconciliation are not
# implemented and validated. Never expose as config or UI switch.
MT5_DEMO_MANAGEMENT_VERIFIED = False


class ExperimentalDemoGateway:
    def __init__(self, mt5, *, enabled=False):
        self._mt5=mt5
        # Explicit opt-in per instance. Not exposed via dashboard or config.
        self._enabled=enabled is True
        self._lock=threading.Lock()

    def submit(self, *, now, pairs, schedule_snapshot, lot_snapshot, ledger, journal):
        out={'ok':False,'allow_live':False,'demo_only':True,'order_attempted':False,
             'reason':'DEMO_GATEWAY_NONAKTIF'}
        if not self._enabled:return out
        if MT5_DEMO_MANAGEMENT_VERIFIED is not True:
            out['reason']='MANAJEMEN_MT5_BELUM_SIAP';return out
        try:
            with self._lock:
                mt5=self._mt5
                if isinstance(now,bool) or not math.isfinite(float(now)) or abs(time.time()-float(now))>5:
                    raise ValueError('WAKTU_TIDAK_MUTAKHIR')
                shadow=inspect_shadow_cycle(mt5,now=now,pairs=pairs,schedule_snapshot=schedule_snapshot,
                    lot_snapshot=lot_snapshot,ledger=ledger,journal=journal)
                if shadow['error']:raise ValueError(shadow['error'])
                if not shadow['candidates']:raise ValueError('TIDAK_ADA_KANDIDAT_VALID')
                candidate=shadow['candidates'][0];sym=candidate['symbol']
                cfg=next(c for c in pairs if c['symbol']==sym)
                snap=read_demo_snapshot(mt5)
                if not snap['ok'] or journal.identity[:2]!=(snap['account']['server'],snap['account']['login']):
                    raise ValueError('AKUN_DEMO_TIDAK_TERVERIFIKASI')
                previous_tickets={p['ticket'] for p in snap['positions']}
                res=journal.reserve(candidate['signal_id'],sym,snap['positions'])
                if not res['ok']:raise ValueError(res['reason'])
                # Reserved state is intentionally left unresolved if any
                # recheck fails; no automatic reset/retry on uncertain state.
                check=inspect_order_demo(mt5,symbol=sym,side=candidate['signal'],lot=lot_snapshot['lots'][cfg['canonical']],
                    cost_estimate=cfg.get('cost_estimate'),magic=journal.identity[2],now=now)
                if not check['ok']:raise ValueError('RECHECK_'+check['reason'])
                fresh=read_demo_snapshot(mt5)
                if not fresh['ok'] or fresh['account']['server']!=snap['account']['server'] or fresh['account']['login']!=snap['account']['login'] or fresh['account']['currency']!=snap['account']['currency'] or fresh['positions']!=snap['positions']:
                    raise ValueError('AKUN_ATAU_POSISI_BERUBAH')
                risk=ledger.check(server=fresh['account']['server'],login=fresh['account']['login'],currency=fresh['account']['currency'],equity=fresh['account']['equity'],now=now,connected=True)
                if not risk.get('allow_entry'):raise ValueError(risk.get('reason','DAILY_INVALID'))
                guard=inspect_guards(prepare_schedule(schedule_snapshot,sym,cfg.get('currencies'),news_coverage_confirmed=True),now)
                if not guard['allow_entry'] or cfg.get('enabled') is not True:raise ValueError('JADWAL_ATAU_PAIR_BERUBAH')
                req=check['request_preview']
                if req.get('sl',0)<=0 or req.get('tp')!=0.0:raise ValueError('SL_ATAU_TP_INVALID')
                marked=journal.mark_attempted(candidate['signal_id'])
                if not marked['ok']:raise ValueError(marked['reason'])
                # MT5 has no account-id parameter on order_send. Even a last
                # read cannot eliminate switching the terminal account here.
                # The user must use an isolated demo-only terminal.
                final=read_demo_snapshot(mt5)
                if not final['ok'] or any(final['account'][k]!=fresh['account'][k] for k in ('server','login','currency')) or final['positions']!=fresh['positions']:
                    raise ValueError('AKUN_ATAU_POSISI_BERUBAH')
                if abs(time.time()-float(now))>5:raise ValueError('WAKTU_TIDAK_MUTAKHIR')
                terminal=mt5.terminal_info();account=mt5.account_info()
                if (terminal is None or account is None or getattr(terminal,'connected',None) is not True or
                    getattr(terminal,'trade_allowed',None) is not True or getattr(terminal,'tradeapi_disabled',None) is not False or
                    getattr(account,'trade_allowed',None) is not True or getattr(account,'trade_expert',None) is not True or
                    type(getattr(account,'trade_mode',None)) is not int or account.trade_mode!=getattr(mt5,'ACCOUNT_TRADE_MODE_DEMO',None) or
                    str(getattr(account,'login',None))!=fresh['account']['login'] or getattr(account,'server',None)!=fresh['account']['server']):
                    raise ValueError('IZIN_ATAU_AKUN_BERUBAH')
                out['order_attempted']=True
                try:result=mt5.order_send(req)
                except Exception:raise ValueError('ORDER_HASIL_TIDAK_PASTI')
                if result is None or type(getattr(mt5,'TRADE_RETCODE_DONE',None)) is not int or type(getattr(result,'retcode',None)) is not int or result.retcode!=mt5.TRADE_RETCODE_DONE:
                    raise ValueError('ORDER_HASIL_TIDAK_PASTI')
                deal=getattr(result,'deal',None)
                if type(deal) is not int or deal<=0:raise ValueError('DEAL_TIDAK_TERVERIFIKASI')
                deals=mt5.history_deals_get(ticket=deal)
                if deals is None or len(deals)!=1:raise ValueError('DEAL_TIDAK_TERVERIFIKASI')
                d=deals[0];position_id=getattr(d,'position_id',None)
                if (type(position_id) is not int or position_id<=0 or getattr(d,'symbol',None)!=sym or
                    getattr(d,'magic',None)!=req['magic'] or getattr(d,'type',None)!=req['type'] or
                    Decimal(str(getattr(d,'volume',None)))!=Decimal(str(req['volume']))):
                    raise ValueError('DEAL_TIDAK_TERVERIFIKASI')
                now_snap=read_demo_snapshot(mt5)
                if not now_snap['ok'] or any(now_snap['account'][k]!=fresh['account'][k] for k in ('server','login','currency')):
                    raise ValueError('AKUN_BERUBAH_SETELAH_ORDER')
                all_positions=mt5.positions_get()
                if all_positions is None:raise ValueError('POSISI_TIDAK_TERVERIFIKASI')
                positions=[p for p in all_positions if getattr(p,'identifier',None)==position_id]
                if len(positions)!=1:raise ValueError('POSISI_TIDAK_TERVERIFIKASI')
                p=positions[0];ticket=getattr(p,'ticket',None)
                if (type(ticket) is not int or ticket<=0 or ticket in previous_tickets or
                    getattr(p,'symbol',None)!=sym or getattr(p,'magic',None)!=req['magic'] or getattr(p,'type',None)!=req['type'] or
                    Decimal(str(getattr(p,'volume',None)))!=Decimal(str(req['volume'])) or
                    Decimal(str(getattr(p,'sl',None)))!=Decimal(str(req['sl'])) or Decimal(str(getattr(p,'tp',None)))!=0):
                    raise ValueError('POSISI_ATAU_SL_TIDAK_TERVERIFIKASI')
                fill=Decimal(str(getattr(p,'price_open',None)))
                cost=Decimal(str(cfg.get('cost_estimate')))
                if not fill.is_finite() or fill<=0 or not cost.is_finite() or cost<0:
                    raise ValueError('HARGA_ATAU_BIAYA_TIDAK_VALID')
                pnl=mt5.order_calc_profit(req['type'],sym,req['volume'],float(fill),float(p.sl))
                risk_at_sl=Decimal(str(pnl))
                if not risk_at_sl.is_finite() or risk_at_sl>=0 or -risk_at_sl+cost>initial_stop_budget(fresh['account']['currency']):
                    raise ValueError('RISIKO_SL_SESUDAH_FILL_TIDAK_TERVERIFIKASI')
                # Caller validates deal/volume/SL before recording ownership.
                confirmed=journal.confirm_open_demo_checked(candidate['signal_id'],ticket,now_snap['positions'],position_id=position_id,open_volume=req['volume'])
                if not confirmed['ok']:raise ValueError('JOURNAL_BELUM_TERVERIFIKASI')
                out.update(ok=True,reason='ORDER_DEMO_TERVERIFIKASI_TERBATAS',ticket=ticket,symbol=sym,sl=p.sl)
        except ValueError as e:
            out['reason']=str(e)
        except (TypeError,InvalidOperation,ArithmeticError,StopIteration,AttributeError):
            out['reason']='DATA_ATAU_HASIL_DEMO_TIDAK_VALID'
        except Exception:
            out['reason']='ERROR_MT5_HASIL_MUNGKIN_TIDAK_PASTI'
        return out
