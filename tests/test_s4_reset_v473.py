"""Reset S4: semua tes terisolasi, tanpa koneksi ke broker nyata."""
import json
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
import cc_broker as broker
import cc_config as cfg
import cc_strategy3 as strategy
import cc_scanner as scanner
import cc_risk as risk
import cc_selfupdate as updater
import command_center as engine

ROOT = Path(__file__).resolve().parents[1]

def test_aturan_dan_parameter_lama_tidak_ada():
    for name in ('ATRTrail','Strategy2State','tp_ladder_decision','tp_hit',
                 'pip_entry_plan','spread_limit','data_quality','atr_at','adx_wilder','journal_exit'):
        assert not hasattr(strategy, name), name
    for name in ('calc_lot','sl_bounds_ok','spread_ok','smart_exit','basket_tp',
                 'money_trail','check_trailing','cooldown_ok','session_ok'):
        assert not hasattr(risk.RiskGuard, name), name
    assert not hasattr(scanner, 'analyze')
    assert strategy.evaluate('X', {}, {'s4_exit': True}, None)['status'] == 'WAIT'
    assert strategy.validate_execution('X', {}, {}, 1, 1, {'tp_rr': 10})[0] is False
    assert all(k not in cfg.DEFAULTS for k in ('market_guard','atr_period','daily_soft_pct','daily_equity_based'))

def test_config_dan_lot_lama_diabaikan(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path('cc_config.json').write_text(json.dumps({'broker_mode':'sim','s3':{'tp_rr':99},
       'market_guard':{'enabled':True},'risk_pct':99,'max_positions':1,
       'daily_soft_pct':90,'symbols':['XAUUSD'],'symbols_force_include':[]}))
    Path('data').mkdir(); old = '{"XAUUSD": 0.72}'
    Path('data/pair_lot.json').write_text(old)
    c = cfg.CCConfig()
    assert c.get('s3') == {} and c.get('risk_pct') is None and c.get('market_guard') is None
    e = engine.CommandCenter(c, log=lambda *a:None)
    assert e.pair_lot == {} and not e.manual_halt and not e.pair_on('XAUUSD')
    with pytest.raises(ValueError, match='strategi kosong'):
        e.set_pair_lot('XAUUSD', .4)
    assert Path('data/pair_lot.json').read_text() == old

def test_loop_posisi_fiktif_broker_tetap_utuh(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    c=cfg.CCConfig(); c._vals.update({'broker_mode':'sim','symbols':['XAUUSD'],
      'symbols_force_include':[],'hist_cloud':{'enabled':False},'scan_interval_sec':0.5})
    e=engine.CommandCenter(c, log=lambda *a:None);e.connect()
    b=e.broker; assert b.is_sim
    b.positions_state.append({'ticket':123,'symbol':'XAUUSD','type':'BUY',
      'lot':0.1,'entry':b.prices['XAUUSD'],'sl':123.0,'tp':9876.0,
      'price':b.prices['XAUUSD'],'pl':0.0,'time':int(time.time()),
      'trailing':False,'manual':True,'point':0.01,'digits':2})
    calls=[]
    for method in ('order_send','modify_sl','close_position'):
        monkeypatch.setattr(b, method, lambda *a, _m=method, **k: calls.append(_m))
    e.connect=lambda:None; e._try_upgrade_live=lambda:None; e._prewarm_loop=lambda:None
    e.set_pair_switch('XAUUSD',True)
    t=threading.Thread(target=e.run,daemon=True);t.start()
    deadline=time.monotonic()+5
    while not Path('data/cc_heartbeat.json').exists() and time.monotonic()<deadline:
        time.sleep(.05)
    assert Path('data/cc_heartbeat.json').exists()
    time.sleep(.6);e.stop();t.join(3);assert not t.is_alive()
    assert not calls and len(b.positions_state)==1
    assert b.positions_state[0]['sl']==123.0 and b.positions_state[0]['tp']==9876.0
    assert not e.candidates and not e.get_status()['risk']['trade_on']
    assert not any('loop error' in a['msg'].lower() for a in e.get_status()['log'])

def test_self_update_menimpa_file_lama_tanpa_data(tmp_path, monkeypatch):
    paths=['python/cc_strategy3.py','python/cc_scanner.py','python/cc_risk.py',
           'python/market_guard.py','python/command_center.py','python/cc_config.py',
           'python/cc_broker.py','python/cc_qtdashboard.py','python/cc_tkdashboard.py','python/cc_dashboard.py']
    for p in paths:
        target=tmp_path/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_text('LEGACY')
    (tmp_path/'data').mkdir();(tmp_path/'data'/'pair_lot.json').write_text('LAMA')
    (tmp_path/'cc_config.json').write_text('KONFIG')
    contents={p:(ROOT/p).read_bytes() for p in paths}
    hashes={p:updater.blob_sha(content) for p,content in contents.items()}
    def fake_fetch(url,token):
        path=urlparse(url).path.split('/contents/',1)[1]
        return contents[path]
    monkeypatch.setattr(updater,'_fetch_raw',fake_fetch)
    planned=updater.plan(root=str(tmp_path),remote=hashes)
    assert set(planned)==set(paths)
    assert set(updater.apply_updates(planned,root=str(tmp_path),expected=hashes))==set(paths)
    assert all((tmp_path/p).read_bytes()==contents[p] for p in paths)
    assert (tmp_path/'data'/'pair_lot.json').read_text()=='LAMA'
    assert (tmp_path/'cc_config.json').read_text()=='KONFIG'


def test_adaptor_mutasi_mt4_mt5_dan_sim_fail_closed(tmp_path, monkeypatch):
    class NoCalls:
        def __getattr__(self, name):
            raise AssertionError("MT5 API tidak boleh dipanggil: " + name)
    monkeypatch.setattr(broker, "mt5", NoCalls())
    mt5=broker.MT5Broker({})
    assert not mt5.order_send("X", "BUY", 1, 3, 5).ok
    assert not mt5.modify_sl(1, 3, 5)
    assert not mt5.close_volume(1, .1).ok
    assert not mt5.close_position(1).ok
    mt4=broker.MT4Broker({"mt4_files_dir":str(tmp_path)})
    for action in ("ORDER", "CLOSE", "MODIFY", "UNKNOWN"):
        with pytest.raises(broker.BridgeError): mt4._cmd(action, "payload")
    assert mt4._seq == 0 and not list(tmp_path.iterdir())
    assert not mt4.order_send("X", "BUY", 1, 3, 5).ok
    assert not mt4.modify_position(1, 3, 5).ok
    assert not mt4.close_position(1).ok
    sim=broker.SimulationBroker({})
    assert not sim.order_send("XAUUSD", "BUY", 1, 3, 5).ok
    assert not sim.modify_sl(1, 3, 5)
    assert not sim.close_position(1).ok
    sim.seed_demo_positions(); assert not sim.positions()


def test_field_data_harian_lama_tetap_ada_tetapi_tidak_aktif(tmp_path):
    class B:
        def account(self): return {"balance":100, "equity":100}
    p=tmp_path/'day.json'
    p.write_text(json.dumps({'date':risk._day_date(), 'balance':100,
        'pause_until':9999999999,'cooldowns':{'X':9999999999},'lain':'jangan hapus'}))
    g=risk.RiskGuard({}, B(), day_file=str(p));g.note_closed('X',-1)
    assert g.pause_until==0 and not hasattr(g,'cooldowns')
    assert json.loads(p.read_text())['lain']=='jangan hapus'
