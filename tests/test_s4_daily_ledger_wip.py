import sys,threading
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from cc_s4_daily_ledger import DailyLedger


def epoch(text):return datetime.fromisoformat(text).timestamp()
def sample(l,now,equity,**kwargs):
    return l.check(server=kwargs.get('server','Broker-Demo'),login=kwargs.get('login','12345'),currency=kwargs.get('currency','IDR'),equity=equity,now=epoch(now),connected=kwargs.get('connected',True))


def test_baseline_equity_latch_reconnect_and_wib_reset(tmp_path):
    path=tmp_path/'risk.sqlite';l=DailyLedger.bootstrap_new(path)
    assert sample(l,'2026-06-01T00:00:01+07:00',5_000_000)['baseline']=='5000000'
    assert sample(l,'2026-06-01T01:00:00+07:00',6_000_000)['allow_entry']
    assert sample(l,'2026-06-01T02:00:00+07:00',5_200_000)['allow_entry']
    assert not sample(l,'2026-06-01T03:00:00+07:00',4_190_000)['allow_entry']
    l=DailyLedger(path)
    assert not sample(l,'2026-06-01T04:00:00+07:00',5_500_000)['allow_entry']
    r=sample(l,'2026-06-02T00:05:00+07:00',4_900_000)
    assert r['allow_entry'] and r['baseline']=='4900000' and not r['allow_live']


def test_usd_exact_threshold_and_separate_accounts(tmp_path):
    l=DailyLedger.bootstrap_new(tmp_path/'risk.sqlite')
    assert sample(l,'2026-06-01T01:00:00+07:00',100,currency='USD')['allow_entry']
    assert sample(l,'2026-06-01T02:00:00+07:00','55.00001',currency='USD')['allow_entry']
    assert not sample(l,'2026-06-01T03:00:00+07:00','55',currency='USD')['allow_entry']
    assert sample(l,'2026-06-01T04:00:00+07:00',100,currency='USD',login='other')['allow_entry']
    assert sample(l,'2026-06-01T04:00:00+07:00',100,currency='USD',server='Another')['allow_entry']


def test_disconnected_invalid_clock_and_currency_fail_closed(tmp_path):
    l=DailyLedger.bootstrap_new(tmp_path/'risk.sqlite');t='2026-06-01T02:00:00+07:00'
    assert not sample(l,t,5_000_000,connected=False)['allow_entry']
    assert not sample(l,t,float('nan'))['allow_entry']
    assert not sample(l,t,True)['allow_entry']
    assert sample(l,t,5_000_000)['allow_entry']
    assert not sample(l,'2026-06-01T01:59:00+07:00',6_000_000)['allow_entry']
    assert not sample(l,'2026-06-01T03:00:00+07:00',100,currency='USD')['allow_entry']
    assert sample(l,'2026-06-01T03:01:00+07:00',5_000_000)['baseline']=='5000000'


def test_missing_corrupt_no_implicit_reset(tmp_path):
    path=tmp_path/'risk.sqlite';l=DailyLedger.bootstrap_new(path)
    sample(l,'2026-06-01T00:00:00+07:00',5_000_000)
    path.unlink()
    assert not sample(l,'2026-06-01T01:00:00+07:00',6_000_000)['allow_entry']
    path.write_bytes(b'bad db')
    assert not sample(l,'2026-06-01T02:00:00+07:00',6_000_000)['allow_entry']
    assert path.read_bytes()==b'bad db'


def test_two_instances_latch_is_serialized(tmp_path):
    path=tmp_path/'risk.sqlite';l=DailyLedger.bootstrap_new(path)
    sample(l,'2026-06-01T00:00:00+07:00',5_000_000)
    barrier=threading.Barrier(2);res=[]
    def run(amount):
        barrier.wait();res.append(sample(DailyLedger(path),'2026-06-01T01:00:00+07:00',amount))
    a=threading.Thread(target=run,args=(4_190_000,));b=threading.Thread(target=run,args=(5_000_000,));a.start();b.start();a.join();b.join()
    assert any(r.get('latched') for r in res)
    assert not sample(l,'2026-06-01T02:00:00+07:00',6_000_000)['allow_entry']
