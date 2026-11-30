"""Experimental single-pass orchestration for an isolated MT5 demo terminal.

Not connected to command center/dashboard. Default disabled, gateway and
manager both retain their hard interlocks; do not use as a trading release.
MT5 operations, ownership, account switching and restart need real demo tests.
"""
import threading
from cc_s4_mt5_demo_manager import ExperimentalDemoManager
from cc_s4_mt5_demo_gateway import ExperimentalDemoGateway
from cc_s4_mt5_demo_reconcile import reconcile_missing_demo


class ExperimentalDemoRuntime:
    def __init__(self, mt5, *, enabled=False):
        self.enabled=enabled is True
        self.manager=ExperimentalDemoManager(mt5,enabled=self.enabled)
        self.gateway=ExperimentalDemoGateway(mt5,enabled=self.enabled)
        self._lock=threading.Lock()

    def cycle(self, *, now, pairs, schedule_snapshot, lot_snapshot, ledger, journal):
        """Manage verified positions before considering one entry.

        Management is evaluated even with pair OFF or daily loss; all journaled
        positions are inspected independently. An error blocks new entry, while
        other tickets can still be attempted. No scheduling or production loop.
        """
        out={'enabled':False,'allow_live':False,'management':[], 'entry':None,'error':None}
        if not self.enabled:
            out['error']='DEMO_RUNTIME_NONAKTIF';return out
        with self._lock:
            con=None
            try:
                # The manager's hard interlock remains the master switch; no
                # journal changes when this runtime is not actually armed.
                import cc_s4_mt5_demo_manager as manager_module
                if manager_module.MANAGEMENT_DEMO_VERIFIED is not True:
                    out['error']='MANAJEMEN_MT5_BELUM_SIAP';return out
                reconciliation=reconcile_missing_demo(self.manager.mt5,journal=journal,enabled=True)
                out['reconciliation']=reconciliation
                con=journal._connect()
                tickets=[x[0] for x in con.execute("SELECT ticket FROM intents WHERE state='OPEN' ORDER BY ticket").fetchall()]
                con.rollback();con.close();con=None
                for ticket in tickets:
                    r=self.manager.manage(now=now,ticket=ticket,pairs=pairs,schedule_snapshot=schedule_snapshot,journal=journal)
                    out['management'].append(r)
                if not reconciliation.get('ok') or any(not r.get('ok') for r in out['management']):
                    out['error']='MANAJEMEN_BELUM_SELESAI';return out
                out['entry']=self.gateway.submit(now=now,pairs=pairs,schedule_snapshot=schedule_snapshot,lot_snapshot=lot_snapshot,ledger=ledger,journal=journal)
                if not out['entry'].get('ok'):
                    out['error']=out['entry'].get('reason','ENTRY_BELUM_SELESAI')
            except Exception:
                out['error']='RUNTIME_DEMO_GAGAL_TERTUTUP'
            finally:
                if con:con.rollback();con.close()
        return out
