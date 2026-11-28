"""Uji template v4.53: tidak trading dan tidak mengubah posisi terbuka."""
import ast
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
import cc_strategy3 as S
import cc_config
import command_center as CC
import backtest4


def test_parameter_lama_diabaikan():
    assert cc_config.DEFAULTS['s3'] == {}
    for key in ('tp_rr', 'tp1_rr', 'tp2_rr', 'bep_at_r', 'sl_money_usd',
                'adx_filter', 'adx_min', 'risk_pct', 'min_score'):
        assert key not in cc_config.DEFAULTS
    assert S.s2_cfg({'s3': {'tp_rr': 42, 's4_exit': True, 'ema_fast': 13}}) == {}


@pytest.mark.parametrize('symbol', ['BTCUSD', 'XAUUSD', 'EURUSD'])
def test_semua_sinyal_menunggu(symbol):
    n = 200
    data = {'info': {'bid': 100, 'point': 0.01},
            'm5': {'time': list(range(n)), 'open': list(range(n)),
                   'high': list(range(1,n+1)), 'low': list(range(n)),
                   'close': list(range(n))}}
    r = S.evaluate(symbol, data, {'s4_exit': True, 'tp_rr': 1}, None)
    assert r['status'] == 'WAIT' and r['exec'] is None
    assert 'kosong' in r['why'].lower() and len(r['spark_ohlc']) == 60


@pytest.mark.parametrize('side', ['BUY', 'SELL', ''])
def test_validasi_selalu_menolak(side):
    r = {'exec': {'sig': side, 'sl': 10, 'tp': 20}}
    assert S.validate_execution('X', r, {}, 10, 11, {'tp_rr': 1})[0] is False


class BrokerAlarm:
    def order_send(self, *a, **kw):
        raise AssertionError('Order tidak boleh dikirim')
    def modify_sl(self, *a, **kw):
        raise AssertionError('SL broker tidak boleh diubah')
    def close_position(self, *a, **kw):
        raise AssertionError('Posisi tidak boleh ditutup')


def test_semua_titik_eksekusi_dan_exit_tidak_panggil_broker():
    b = BrokerAlarm()
    ns = SimpleNamespace(broker=b, candidates={'X': {'side': 'BUY'}})
    for fn in (CC.CommandCenter.try_execute, CC.CommandCenter._try_execute_s2):
        for strat in ('S2', 'S1', None):
            res = {'symbol': 'X', 'strategy': strat, 'side': 'BUY', 'score': 100,
                   'status': 'READY', 'exec': {'sig': 'BUY', 'sl': 2, 'tp': 3}}
            fn(ns, res, [])
            assert res['status'] == 'BLOCKED'
    assert not ns.candidates
    CC.CommandCenter._s2_manage_exits(ns)
    CC.CommandCenter._sim_force_signal(ns, [])


def test_tidak_ada_panggilan_order_atau_modifikasi_posisi_di_engine():
    source = (Path(CC.__file__)).read_text(encoding='utf8')
    tree = ast.parse(source)
    forbidden = {'order_send', 'close_position', 'close_volume', 'modify_sl'}
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr in forbidden]
    assert calls == []


def test_backtest_lama_tidak_dijalankan():
    with pytest.raises(RuntimeError, match='menunggu strategi baru'):
        backtest4.replay_pair({}, {}, {})


def test_bendera_ui_tidak_terlihat_aktif():
    src = Path(CC.__file__).read_text(encoding='utf8')
    ui = (Path(CC.__file__).parent / 'cc_qtdashboard.py').read_text(encoding='utf8')
    assert '"strategy_empty": True' in src
    assert 'trade_on = False' in src
    assert 'STRATEGI KOSONG; ENTRY & EXIT OTOMATIS OFF' in ui
    assert 'halted = bool(rsk.get("manual_halt"))' in ui
