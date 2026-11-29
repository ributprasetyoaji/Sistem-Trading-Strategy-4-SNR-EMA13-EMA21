"""Rangkaian paper dengan candle, akun dan posisi fiktif."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import cc_s4_paper_plan as P
from test_s4_candidate_preparation import samples, NOW

def context():
    h,m5,m1=samples('SELL')
    return dict(now=NOW,symbol='XAUUSDm',pair_enabled=True,lot=.04,currency='IDR',
       baseline_equity=5_000_000,current_equity=5_000_000,positions=[],s4_positions=[],
       weekend={'always_open':True},
       news={'start':NOW-7200,'end':NOW+7200,'events':[],'currencies':['USD']},
       h1=h,m5=m5,m1=m1)

def test_sinyal_lengkap_tetap_tidak_izin_live():
    r=P.inspect_pair(**context())
    assert r['signal']=='SELL' and r['paper_candidate'] and not r['allow_live']
    assert r['lot_manual']==.04 and r['stop_budget']==270000
    assert P.rank_paper_candidates([r],[])==[r]
    assert r['symbol']=='XAUUSDm' and r['confirmed_at'] > 0

def test_filter_penting_gagal_tidak_ada_sinyal_live():
    variants=[{'lot':0},{'lot':float('nan')},{'pair_enabled':False},
      {'weekend':None},{'news':None},{'positions':None},
      {'positions':[{'symbol':'XAUUSDm','magic':0}]},
      {'current_equity':4_190_000},{'currency':'EUR'}]
    for variant in variants:
        ctx=context();ctx.update(variant);r=P.inspect_pair(**ctx)
        assert not r['paper_candidate'] and not r['allow_live'] and not r['signal'], variant

def test_news_berikan_intent_hanya_paper():
    ctx=context();ctx['news']['events']=[{'time':NOW+1800,'currency':'USD'}]
    r=P.inspect_pair(**ctx)
    assert r['news_close_intent'] and not r['allow_live'] and not r['paper_candidate']

def test_maks_dua_posisi_s4_tapi_akun_lain_tetap_mencegah_pair_sama():
    c=context();c['s4_positions']=[{'symbol':'BTCUSD'},{'symbol':'EURUSD'}]
    assert P.inspect_pair(**c)['reason']=='MAKSIMUM_DUA_POSISI_S4'
    c['s4_positions']=[{'symbol':'BTCUSD'}]
    assert P.inspect_pair(**c)['paper_candidate']
    c['positions']=[{'symbol':'XAUUSDm','manual':True}]
    assert not P.inspect_pair(**c)['paper_candidate']
    c['positions']=[];c['s4_positions']=None
    assert not P.inspect_pair(**c)['paper_candidate']

def test_ranking_pertama_bukan_probabilitas():
    def c(sym,t):return {'symbol':sym,'confirmed_at':t,'signal_id':sym+str(t),'paper_candidate':True,'allow_live':False}
    a,b,d=c('EURUSD',30),c('BTCUSD',10),c('XAUUSD',20)
    assert P.rank_paper_candidates([a,d,b],[])==[b,d]
    assert P.rank_paper_candidates([a,d,b],[{'symbol':'SOLUSD'}])==[b]
    assert P.rank_paper_candidates([a,d,b],[{'symbol':'SOLUSD'},{'symbol':'XRPUSD'}])==[]
    assert P.rank_paper_candidates([a,b],None)==[]
