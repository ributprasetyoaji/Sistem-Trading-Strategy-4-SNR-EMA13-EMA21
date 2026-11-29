"""Trace uji lokal, seluruh posisi/order fiktif di memori; tidak ada broker."""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
import sys
root=Path(__file__).resolve().parent
sys.path[:0]=[str(root/'python'),str(root/'tests')]
from cc_s4_daily_ledger import DailyLedger
from cc_s4_fake_integration import FakeBroker,FakeSession,OWNER
from test_s4_fake_integration_wip import ctx,schedule,NOW,WIB
with TemporaryDirectory() as t:
    b=FakeBroker();b.seed_other('XAUUSDm')
    s=FakeSession(b,DailyLedger.bootstrap_new(Path(t)/'risk.sqlite'))
    names=['XAUUSDm','USTEC','EURUSD'];c=ctx(names)
    r=s.cycle(**c)
    print('Account dummy, modal awal IDR 5.000.000; berita dan posisi hanya fake.')
    print('ENTRY FAKE:',[(p['symbol'],p['side'],str(p['sl']),p['tp']) for p in r['opened']])
    print('PAIR MANUAL:',r['blocked'].get('XAUUSDm'),' | posisi manual tetap ada')
    for sym in ('USTEC','EURUSD'):
        c['pairs'][sym]['pair_enabled']=False
        c['pairs'][sym]['floating_profit']=270_000
        c['pairs'][sym]['spec'].update(bid='80',ask='80.02')
    c['now']=NOW+1;r=s.cycle(**c)
    print('TRAILING FAKE +270.000:',len(r['trailed']),'posisi S4; manual tidak dikelola')
    when=datetime.fromtimestamp(NOW+60+1800,WIB)
    event={'date':when.strftime('%Y-%m-%d'),'time':when.strftime('%H:%M'),'currency':'USD','title':'FIKTIF'}
    c.update(now=NOW+60,equity=4_190_000,schedule=schedule(names,[event]));r=s.cycle(**c)
    print('T-30 NEWS FAKE:',len(r['news_closed']),'posisi S4 ditutup dalam memori |',r.get('error'))
    print('POSISI TERSISA:',[(p['symbol'],p['owner']) for p in b.positions()])
    c.update(now=NOW+61,equity=5_500_000);r=s.cycle(**c)
    print('EKUITAS PULIH DI HARI SAMA:',r.get('error'),'| entry fake:',len(r['opened']))
    assert len(b.positions())==1 and b.positions()[0]['owner']=='MANUAL_FAKE' and r.get('error')=='DAILY_LOSS'
    print('ALLOW_LIVE:',r['allow_live'])
