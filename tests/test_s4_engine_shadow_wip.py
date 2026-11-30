import sys,threading
from pathlib import Path
from types import SimpleNamespace as N
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_broker
import cc_config as C
from command_center import CommandCenter
from test_s4_mt5_shadow_cycle_wip import setup
from test_s4_candidate_preparation import NOW


def engine(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path);cfg=C.CCConfig()
    cfg._vals.update({'broker_mode':'sim','symbols':['XAUUSD'],'symbols_force_include':[],
        's4_shadow_enabled':True,'s4_shadow_magic':8455001,
        's4_shadow_pairs':{'XAUUSD':{'currencies':['USD'],'cost_estimate':'0.07'}}})
    e=CommandCenter(cfg,log=lambda *_:None);e.connect()
    mt5,a=setup(tmp_path/'data')
    # Setup creates correctly named temporary ledgers, no implicit bootstrap.
    (tmp_path/'data'/'daily.sqlite').rename(tmp_path/'data'/'s4_shadow_daily.sqlite')
    (tmp_path/'data'/'journal.sqlite').rename(tmp_path/'data'/'s4_demo_orders.sqlite')
    e.schedule=a['schedule_snapshot'];e.lot_draft=a['lot_snapshot']
    class Store:
        def __init__(self,x):self.x=x
        def snapshot(self):return self.x
    e.schedule=Store(e.schedule);e.lot_draft=Store(e.lot_draft)
    e.broker=N(kind='MT5',is_sim=False,connected=True,_ipc=threading.RLock())
    e.resolved={'XAUUSD':'XAUUSD'};e.pair_sw={'XAUUSD':True}
    monkeypatch.setattr(cc_broker,'mt5',mt5)
    return e,mt5

def test_engine_shadow_runs_real_signal_pipeline_but_never_order(tmp_path,monkeypatch):
    e,mt5=engine(tmp_path,monkeypatch);e._s4_shadow_step(NOW)
    status=e.s4_shadow_status
    assert status['phase']=='SHADOW' and len(status['candidates'])==1 and mt5.requests
    assert not status['entry_enabled'] and not status['exit_enabled'] and not status['order_sent']

def test_shadow_off_by_default_and_sim_or_missing_ledger_fail_closed(tmp_path,monkeypatch):
    e,mt5=engine(tmp_path,monkeypatch);e.cfg._vals['s4_shadow_enabled']=False;e._s4_shadow_step(NOW)
    assert e.s4_shadow_status['phase']=='OFF' and not mt5.requests
    e.cfg._vals['s4_shadow_enabled']=True;e.broker.kind='SIM';e._s4_shadow_step(NOW)
    assert e.s4_shadow_status['reason']=='MT5_DEMO_TIDAK_TERHUBUNG' and not mt5.requests
    e._s4_shadow_last=0;e.broker.kind='MT5';(tmp_path/'data'/'s4_shadow_daily.sqlite').unlink();e._s4_shadow_step(NOW)
    assert e.s4_shadow_status['reason']=='LEDGER_ATAU_JOURNAL_BELUM_TERSEDIA' and not mt5.requests

def test_live_account_and_unknown_config_fail_closed(tmp_path,monkeypatch):
    e,mt5=engine(tmp_path,monkeypatch);mt5.account.trade_mode=2;e._s4_shadow_step(NOW)
    assert e.s4_shadow_status['reason']=='AKUN_DEMO_TIDAK_TERVERIFIKASI' and not mt5.requests
    e._s4_shadow_last=0;mt5.account.trade_mode=0;e.cfg._vals['s4_shadow_pairs']={'UNKNOWN':{}}
    e._s4_shadow_step(NOW);assert e.s4_shadow_status['reason']=='MAPPING_PAIR_BELUM_TERVERIFIKASI'

def test_manual_halt_or_pair_off_does_not_return_candidates(tmp_path,monkeypatch):
    e,mt5=engine(tmp_path,monkeypatch);e.manual_halt=True;e._s4_shadow_step(NOW)
    assert not e.s4_shadow_status['candidates'] and not mt5.requests


def test_qt_shadow_banner_explicitly_says_entry_exit_off(tmp_path,monkeypatch):
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    import cc_qtdashboard as Q
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([])
    monkeypatch.chdir(tmp_path);cfg=C.CCConfig()
    cfg._vals.update({'broker_mode':'sim','symbols':['XAUUSD'],'symbols_force_include':[]})
    e=CommandCenter(cfg,log=lambda *_:None);e.connect()
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True;d._tf_refresh=lambda *_:None
    try:
        state=e.get_status();state['s4_shadow']={'phase':'SHADOW','entry_enabled':False,'exit_enabled':False}
        d.snap=state;d._apply(state)
        assert 'SHADOW' in d.lb_status.text() and 'ENTRY & EXIT OTOMATIS OFF' in d.lb_status.text()
        assert state['risk']['trade_on'] is False and state['strategy_empty'] is True
    finally:d.close();e.broker.shutdown()


def test_shadow_disabling_clears_previous_status(tmp_path,monkeypatch):
    e,mt5=engine(tmp_path,monkeypatch);e._s4_shadow_step(NOW)
    assert e.s4_shadow_status['phase']=='SHADOW'
    e.cfg._vals['s4_shadow_enabled']=False;e._s4_shadow_step(NOW+1)
    assert e.s4_shadow_status['phase']=='OFF' and not e.s4_shadow_status['entry_enabled']
