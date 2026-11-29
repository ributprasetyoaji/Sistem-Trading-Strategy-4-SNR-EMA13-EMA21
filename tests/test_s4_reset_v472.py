"""Penghapusan blueprint; template tidak boleh entry atau mengubah broker."""
import ast, importlib, os, sys
from pathlib import Path
from types import SimpleNamespace
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import command_center as C
import cc_strategy3 as S
import cc_s4_blueprint as B
import cc_config


def test_blueprint_dikosongkan_tanpa_sisa_fungsi_atau_parameter():
    tree=ast.parse(Path(B.__file__).read_text(encoding='utf8'))
    assert len(tree.body)==1 and isinstance(tree.body[0],ast.Expr) and isinstance(tree.body[0].value,ast.Constant)
    assert set(k for k in vars(B) if not k.startswith('__'))==set()
    source=Path(C.__file__).read_text(encoding='utf8')
    assert 'cc_s4_blueprint' not in source
    assert cc_config.DEFAULTS['s3']=={}


def test_template_kosong_blokir_buy_sell_dan_tidak_panggil_broker():
    class Alarm:
        def __getattr__(self,n):raise AssertionError('broker tidak boleh dipanggil: '+n)
    ns=SimpleNamespace(broker=Alarm(),candidates={'XAUUSD':{'side':'BUY'}})
    for side in ('BUY','SELL'):
        res={'symbol':'XAUUSD','side':side,'status':'READY','exec':{'sig':side}}
        C.CommandCenter.try_execute(ns,res,[])
        assert res['status']=='BLOCKED' and not ns.candidates
        assert S.validate_execution('XAUUSD',res,{},10,11)[0] is False
        out=S.evaluate('XAUUSD',{'info':{},'m5':{}},None,None)
        assert out['exec'] is None and out['status']=='WAIT'
    C.CommandCenter._s2_manage_exits(ns)


def test_chart_ema8_dan_ao_tetap_tampilan_bukan_entry():
    import cc_qtdashboard as Q
    source=Path(Q.__file__).read_text(encoding='utf8')
    assert 'ema8 = _ema_series(srcv, 8)' in source
    assert 'def _paint_awesome' in source
    assert 'STRATEGI KOSONG; ENTRY & EXIT OTOMATIS OFF' in source
