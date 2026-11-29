import sys, threading
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_demo_order_journal import DemoJournal


def make(tmp_path):return DemoJournal.bootstrap_new(tmp_path/'journal.sqlite','DemoServer','12345',8455001)
def p(ticket,symbol,magic=8455001):return {'ticket':ticket,'symbol':symbol,'magic':magic}
def open_fake(j,signal,symbol,ticket,positions):
    assert j.reserve(signal,symbol,positions)['ok']
    assert j.mark_attempted(signal)['ok']
    updated=positions+[p(ticket,symbol)]
    assert j.confirm_open_fake(signal,ticket,updated)['ok']
    return updated

def test_no_double_pair_and_manual_does_not_take_s4_slot(tmp_path):
    j=make(tmp_path);pos=[p(90,'XAUUSD',0)]
    assert j.reserve('sig1','XAUUSD',pos)['reason']=='PAIR_SUDAH_MEMILIKI_POSISI'
    pos=open_fake(j,'sig2','USTEC',1,pos)
    pos=open_fake(j,'sig3','EURUSD',2,pos)
    assert j.reserve('sig4','GBPUSD',pos)['reason']=='MAKSIMUM_DUA_POSISI'
    assert len(pos)==3

def test_restart_never_retries_uncertain_order(tmp_path):
    j=make(tmp_path);assert j.reserve('sig1','XAUUSD',[])['ok']
    j=DemoJournal(tmp_path/'journal.sqlite','DemoServer','12345',8455001)
    assert j.reserve('sig2','EURUSD',[])['reason']=='ORDER_BELUM_TERREKONSILIASI'
    assert j.mark_attempted('sig1')['ok']
    j=DemoJournal(tmp_path/'journal.sqlite','DemoServer','12345',8455001)
    assert j.reserve('sig2','EURUSD',[])['reason']=='ORDER_BELUM_TERREKONSILIASI'
    assert not j.mark_attempted('sig1')['ok']

def test_confirm_requires_reserved_attempt_snapshot_ticket_symbol_magic(tmp_path):
    j=make(tmp_path);j.reserve('s','XAUUSD',[])
    assert not j.confirm_open_fake('s',1,[p(1,'XAUUSD')])['ok']
    j.mark_attempted('s')
    assert not j.confirm_open_fake('s',1,[p(1,'XAUUSD',0)])['ok']
    assert not j.confirm_open_fake('s',2,[p(1,'XAUUSD')])['ok']
    assert not j.confirm_open_fake('s',1,[p(1,'EURUSD')])['ok']
    assert j.confirm_open_fake('s',1,[p(1,'XAUUSD')])['ok']
    assert j.reserve('s','GBPUSD',[p(1,'XAUUSD')])['reason']=='SINYAL_SUDAH_DIGUNAKAN'

def test_invalid_unknown_snapshots_never_interpreted_as_empty(tmp_path):
    j=make(tmp_path)
    for snap in (None,[{}],[p(1,'XAUUSD'),p(1,'EURUSD')],[p(0,'XAUUSD')]):
        assert not j.reserve('s','GBPUSD',snap)['ok']
    assert j.reserve('s','GBPUSD',[p(1,'XAUUSD')])['reason']=='MAGIC_ATAU_POSISI_TIDAK_DIKENAL'
    assert j.reserve('s','GBPUSD',[])['ok']

def test_missing_broker_position_and_account_switch_fail_closed(tmp_path):
    j=make(tmp_path);pos=open_fake(j,'s','XAUUSD',1,[])
    assert j.reserve('t','GBPUSD',[])['reason']=='POSISI_S4_BELUM_TERREKONSILIASI'
    other=DemoJournal(tmp_path/'journal.sqlite','DemoServer','999',8455001)
    assert other.reserve('t','GBPUSD',pos)['reason']=='IDENTITAS_JOURNAL_TIDAK_COCOK'
    (tmp_path/'journal.sqlite').unlink()
    assert not j.reserve('t','GBPUSD',pos)['ok']

def test_two_writers_race_only_one_reserved(tmp_path):
    j=make(tmp_path);barrier=threading.Barrier(2);out=[]
    def run(signal,symbol):
        barrier.wait();out.append(j.reserve(signal,symbol,[]))
    a=threading.Thread(target=run,args=('a','XAUUSD'));b=threading.Thread(target=run,args=('b','EURUSD'))
    a.start();b.start();a.join();b.join()
    assert sum(x['ok'] for x in out)==1 and not any(x['allow_live'] or x['order_sent'] for x in out)

def test_corrupt_db_or_invalid_identity_fails_closed(tmp_path):
    j=make(tmp_path);(tmp_path/'journal.sqlite').write_text('broken')
    assert not j.reserve('s','XAUUSD',[])['ok']
    with pytest.raises(ValueError):DemoJournal(tmp_path/'x','Demo','123',True)
    with pytest.raises(FileExistsError):make(tmp_path)
