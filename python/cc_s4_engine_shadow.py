"""Optional WIP-only CommandCenter S4 shadow adapter. Never sends an order.

Requires explicit settings and an existing demo journal and separate shadow ledger.
It never creates or resets them. The shadow ledger records baseline/latch locally;
it does not mutate broker positions or enable entry.
"""
import os
from cc_s4_mt5_snapshot import read_demo_snapshot
from cc_s4_daily_ledger import DailyLedger
from cc_s4_demo_order_journal import DemoJournal
from cc_s4_mt5_shadow_cycle import inspect_shadow_cycle


def run_shadow(engine, mt5, now):
    status={'phase':'BLOCKED','reason':'SHADOW_BELUM_SIAP','entry_enabled':False,
            'exit_enabled':False,'order_sent':False,'allow_live':False,'candidates':[],'blocked':{}}
    try:
        b=engine.broker
        if b is None or getattr(b,'kind',None)!='MT5' or getattr(b,'is_sim',True) or not getattr(b,'connected',False):
            raise ValueError('MT5_DEMO_TIDAK_TERHUBUNG')
        mapping=engine.cfg.get('s4_shadow_pairs')
        magic=engine.cfg.get('s4_shadow_magic')
        if not isinstance(mapping,dict) or not mapping or len(mapping)>22 or type(magic) is not int or magic<=0:
            raise ValueError('PENGATURAN_SHADOW_BELUM_LENGKAP')
        pairs=[]
        for canonical,settings in mapping.items():
            if not isinstance(canonical,str) or canonical not in engine.resolved or not isinstance(settings,dict):
                raise ValueError('MAPPING_PAIR_BELUM_TERVERIFIKASI')
            pairs.append({'canonical':canonical,'symbol':engine.resolved[canonical],
                          'enabled':engine.pair_on(canonical) and not engine.manual_halt,
                          'currencies':settings.get('currencies'),
                          'cost_estimate':settings.get('cost_estimate')})
        # No journal auto-creation: lost state cannot silently reset limits.
        risk_path=os.path.join('data','s4_shadow_daily.sqlite')
        journal_path=os.path.join('data','s4_demo_orders.sqlite')
        if not os.path.isfile(risk_path) or not os.path.isfile(journal_path):
            raise ValueError('LEDGER_ATAU_JOURNAL_BELUM_TERSEDIA')
        snap=read_demo_snapshot(mt5)
        if not snap['ok']:raise ValueError('AKUN_DEMO_TIDAK_TERVERIFIKASI')
        account=snap['account']
        journal=DemoJournal(journal_path,account['server'],account['login'],magic)
        result=inspect_shadow_cycle(mt5,now=now,pairs=pairs,schedule_snapshot=engine.schedule.snapshot(),
                                    lot_snapshot=engine.lot_draft.snapshot(),ledger=DailyLedger(risk_path),journal=journal)
        status['blocked']=result.get('blocked',{})
        status['candidates']=result.get('candidates',[])
        if result.get('error'):raise ValueError(result['error'])
        status.update(phase='SHADOW',reason='ANALISA_SAJA_BUKAN_ENTRY')
    except ValueError as e:status['reason']=str(e)
    except Exception:status['reason']='SHADOW_GAGAL_TERTUTUP'
    return status
