import sys
from pathlib import Path
from types import SimpleNamespace as N
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_mt5_snapshot import read_demo_snapshot

class Fake:
    ACCOUNT_TRADE_MODE_DEMO=0;ACCOUNT_MARGIN_MODE_RETAIL_HEDGING=2
    def __init__(self):
        self.term=N(connected=True);self.acc=N(login=123,server='Demo',currency='USD',equity=278.0,trade_mode=0,margin_mode=2)
        self.pos=[N(ticket=1,identifier=1,symbol='XAUUSDm',magic=0),N(ticket=2,identifier=2,symbol='USTEC',magic=99)]
    def terminal_info(self):return self.term
    def account_info(self):return self.acc
    def positions_get(self):return self.pos
    def order_send(self,*a):raise AssertionError('Must not send')

def test_snapshot_includes_all_positions_without_magic_filter():
    result=read_demo_snapshot(Fake())
    assert result['ok'] and not result['allow_live'] and len(result['positions'])==2
    assert result['positions'][0]=={'ticket':1,'symbol':'XAUUSDm','magic':0,'identifier':1}

@pytest.mark.parametrize('field,value', [('trade_mode',2),('trade_mode',False),('margin_mode',0),('currency','EUR'),('equity',0),('equity',float('nan')),('login',False),('server','')])
def test_invalid_account_or_live_not_allowed(field,value):
    m=Fake();setattr(m.acc,field,value);assert not read_demo_snapshot(m)['ok']

@pytest.mark.parametrize('positions',[None,[N(ticket=1,identifier=1,symbol='X',magic=None)],[N(ticket=1,identifier=1,symbol='X',magic=0),N(ticket=1,identifier=1,symbol='Y',magic=0)]])
def test_unavailable_invalid_or_duplicated_positions_never_empty(positions):
    m=Fake();m.pos=positions;assert not read_demo_snapshot(m)['ok']

def test_switch_account_during_snapshot_fails_closed():
    m=Fake();a=m.acc;b=N(**vars(a));b.login=456;seq=iter([a,b]);m.account_info=lambda:next(seq)
    assert not read_demo_snapshot(m)['ok']

def test_disconnect_or_exception_fails_closed():
    m=Fake();m.term.connected=False;assert not read_demo_snapshot(m)['ok']
    m=Fake();m.positions_get=lambda:(_ for _ in ()).throw(RuntimeError('offline'));assert not read_demo_snapshot(m)['ok']

def test_raw_fake_snapshot_to_journal_with_manual_position(tmp_path):
    from cc_s4_demo_order_journal import DemoJournal
    m=Fake();snap=read_demo_snapshot(m);a=snap['account']
    j=DemoJournal.bootstrap_new(tmp_path/'j.sqlite',a['server'],a['login'],8455001)
    assert j.reserve('s','XAUUSDm',snap['positions'])['reason']=='PAIR_SUDAH_MEMILIKI_POSISI'
    assert j.reserve('t','EURUSD',snap['positions'])['ok']
