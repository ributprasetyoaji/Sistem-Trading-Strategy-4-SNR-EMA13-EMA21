"""Audit kode S4 kosong: hanya tes statis dan objek palsu, tanpa broker live."""
import ast
from pathlib import Path
import os
import sys
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
import command_center as C
import cc_broker as B
import cc_config as CFG
import cc_strategy3 as S

ROOT = Path(__file__).resolve().parents[1]

def test_tidak_ada_pemanggilan_mutasi_dalam_kode_python():
    mutation={'order_send','modify_sl','modify_position','close_position','close_volume'}
    for p in (ROOT/'python').glob('*.py'):
        tree=ast.parse(p.read_text(encoding='utf-8'))
        calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
               and isinstance(n.func,ast.Attribute) and n.func.attr in mutation]
        if p.name in ('cc_s4_mt5_demo_gateway.py', 'cc_s4_mt5_demo_manager.py'):
            # Gateway dan manager eksperimental khusus demo dengan opt-in eksplisit;
            # tidak terhubung engine/dashboard dan belum dirilis ke main.
            assert len(calls) == 1 and calls[0].func.attr == 'order_send'
        else:
            assert not calls, (p.name, [n.lineno for n in calls])

def test_tidak_ada_implementasi_aturan_lama():
    names={'calc_lot','sl_bounds_ok','spread_ok','smart_exit','basket_tp',
           'money_trail','check_trailing','cooldown_ok','fresh_entry_ok',
           'session_ok','tp_ladder_decision','pip_entry_plan','sniper_m5',
           's4_reversal','s4_structure','s4_bias'}
    for p in (ROOT/'python').glob('*.py'):
        tree=ast.parse(p.read_text(encoding='utf-8'))
        defs={n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        assert not defs.intersection(names), (p.name, defs.intersection(names))
    assert S.s2_cfg({'s3':{'tp_rr':1}})=={}
    assert S.evaluate('X',{}, {'s4_exit':True},None)['exec'] is None
    assert S.validate_execution('X',{}, {}, 1,2)[0] is False
    assert not {'risk_pct','market_guard','atr_period','deviation_points'} & CFG.DEFAULTS.keys()

def test_perintah_eksekusi_diblokir_walau_sinyal_dipalsukan():
    class NoTrade:
        def __getattr__(self,n):
            raise AssertionError('broker tidak boleh dipanggil: '+n)
    c=SimpleNamespace(broker=NoTrade(),candidates={'X':{'exec':True}})
    for f in (C.CommandCenter.try_execute,C.CommandCenter._try_execute_s2):
        row={'symbol':'X','exec':{'sig':'BUY'},'status':'READY'}
        f(c,row,[])
        assert row['status']=='BLOCKED' and not c.candidates
    assert C.CommandCenter._s2_manage_exits(c) is None

def test_api_bridge_mt4_read_only_pra_berkas(tmp_path):
    br=B.MT4Broker({'mt4_files_dir':str(tmp_path)})
    for action in ('ORDER','MODIFY','CLOSE','order','UNKNOWN'):
        try: br._cmd(action, 'payload')
        except B.BridgeError: pass
        else: raise AssertionError(action)
    assert not list(tmp_path.iterdir())
