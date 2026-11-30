import sys, threading
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_demo_order_journal import DemoJournal


def make(tmp_path):return DemoJournal.bootstrap_new(tmp_path/'journal.sqlite','DemoServer','12345',8455001)
def p(ticket,symbol,magic=8455001):return {'ticket':ticket,'symbol':symbol,'magic':magic,'identifier':ticket}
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


def test_pending_management_blocks_entries_across_restart(tmp_path):
    j=make(tmp_path);pos=open_fake(j,'s','XAUUSD',1,[])
    op=j.begin_management('s',1,'TRAIL',pos,side='BUY',old_sl='100',target_sl='101')
    assert op['ok']
    j=DemoJournal(tmp_path/'journal.sqlite','DemoServer','12345',8455001)
    assert j.reserve('next','EURUSD',pos)['reason']=='MANAJEMEN_BELUM_TERREKONSILIASI'
    bad=[dict(pos[0],sl='100')]
    assert not j.confirm_management_fake(op['action_id'],bad)['ok']
    assert not j.reserve('next','EURUSD',pos)['ok']
    assert j.confirm_management_fake(op['action_id'],[dict(pos[0],sl='101')])['ok']
    assert j.reserve('next','EURUSD',pos)['ok']


def test_close_requires_ownership_and_absent_position_in_complete_snapshot(tmp_path):
    j=make(tmp_path);pos=open_fake(j,'s','XAUUSD',1,[])
    assert not j.begin_management('s',1,'CLOSE',[p(1,'XAUUSD',0)])['ok']
    op=j.begin_management('s',1,'CLOSE',pos);assert op['ok']
    assert not j.confirm_management_fake(op['action_id'],pos)['ok']
    assert not j.confirm_management_fake(op['action_id'],None)['ok']
    assert j.confirm_management_fake(op['action_id'],[])['ok']
    assert j.reserve('s','XAUUSD',[])['reason']=='SINYAL_SUDAH_DIGUNAKAN'
    assert j.reserve('new','XAUUSD',[])['ok']


@pytest.mark.parametrize('side,old,new',[('BUY','100','99'),('BUY','100','100'),('SELL','100','101'),('SELL','100','100'),('SELL','100','nan')])
def test_trailing_never_widens(side,old,new,tmp_path):
    j=make(tmp_path);pos=open_fake(j,'s','XAUUSD',1,[])
    assert not j.begin_management('s',1,'TRAIL',pos,side=side,old_sl=old,target_sl=new)['ok']
    assert j.reserve('next','EURUSD',pos)['ok']


def test_legacy_or_missing_action_table_fails_closed_without_overwriting(tmp_path):
    import sqlite3
    j=make(tmp_path)
    with sqlite3.connect(tmp_path/'journal.sqlite') as con:con.execute('DROP TABLE actions')
    assert not j.reserve('s','XAUUSD',[])['ok']
    with sqlite3.connect(tmp_path/'journal.sqlite') as con:
        assert con.execute('SELECT COUNT(*) FROM intents').fetchone()[0]==0


def test_urgent_close_known_position_allowed_despite_unknown_entry(tmp_path):
    j=make(tmp_path);pos=open_fake(j,'s','XAUUSD',1,[])
    assert j.reserve('pending','EURUSD',pos)['ok']
    assert j.mark_attempted('pending')['ok']
    assert j.begin_management('s',1,'TRAIL',pos,side='BUY',old_sl='100',target_sl='101')['reason']=='ORDER_BELUM_TERREKONSILIASI'
    action=j.begin_management('s',1,'CLOSE',pos);assert action['ok']
    assert j.begin_management('s',1,'CLOSE',pos)['reason']=='AKSI_TICKET_BELUM_TERREKONSILIASI'
    assert j.confirm_management_fake(action['action_id'],[])['ok']
    assert j.reserve('new','GBPUSD',[])['reason']=='ORDER_BELUM_TERREKONSILIASI'


def test_old_schema_is_not_automatically_recreated_or_migrated(tmp_path):
    import sqlite3
    j=make(tmp_path);path=tmp_path/'journal.sqlite'
    with sqlite3.connect(path) as con:con.execute('UPDATE meta SET version=1')
    assert not j.reserve('s','XAUUSD',[])['ok']
    with sqlite3.connect(path) as con:assert con.execute('SELECT version FROM meta').fetchone()==(1,)


def test_emergency_close_other_ticket_while_one_close_uncertain(tmp_path):
    j=make(tmp_path);pos=open_fake(j,'s1','XAUUSD',1,[]);pos=open_fake(j,'s2','EURUSD',2,pos)
    first=j.begin_management('s1',1,'CLOSE',pos);assert first['ok']
    assert j.begin_management('s1',1,'CLOSE',pos)['reason']=='AKSI_TICKET_BELUM_TERREKONSILIASI'
    second=j.begin_management('s2',2,'CLOSE',pos);assert second['ok']
    assert j.confirm_management_fake(second['action_id'],[p(1,'XAUUSD')])['ok']
    assert j.reserve('other','GBPUSD',[p(1,'XAUUSD')])['reason']=='MANAJEMEN_BELUM_TERREKONSILIASI'


def test_position_identifier_mismatch_or_reticket_never_confirms_close(tmp_path):
    j=make(tmp_path);pos=open_fake(j,'s','XAUUSD',1,[])
    changed=[dict(pos[0],identifier=7)]
    assert not j.reserve('next','EURUSD',changed)['ok']
    assert not j.begin_management('s',1,'CLOSE',changed)['ok']
    action=j.begin_management('s',1,'CLOSE',pos);assert action['ok']
    reticketed=[dict(pos[0],ticket=2)]
    assert not j.confirm_management_fake(action['action_id'],reticketed)['ok']
    assert not j.reserve('next','EURUSD',reticketed)['ok']


@pytest.mark.parametrize('version',[1,2])
def test_older_journal_version_blocked_without_reset(tmp_path,version):
    import sqlite3
    j=make(tmp_path);path=tmp_path/'journal.sqlite'
    with sqlite3.connect(path) as con:
        con.execute('INSERT INTO intents(signal,symbol,state) VALUES (?,?,?)',('saved','XAUUSD','RESERVED'))
        con.execute('UPDATE meta SET version=?',(version,))
    assert not j.reserve('new','EURUSD',[])['ok']
    with sqlite3.connect(path) as con:
        assert con.execute('SELECT version FROM meta').fetchone()==(version,)
        assert con.execute('SELECT signal FROM intents').fetchall()==[('saved',)]


def test_invalid_open_volume_fails_closed(tmp_path):
    j=make(tmp_path);assert j.reserve('s','XAUUSD',[])['ok'];assert j.mark_attempted('s')['ok']
    assert not j.confirm_open_demo_checked('s',1,[p(1,'XAUUSD')],position_id=1,open_volume='broken')['ok']
    assert j.reserve('new','EURUSD',[])['reason']=='ORDER_BELUM_TERREKONSILIASI'
