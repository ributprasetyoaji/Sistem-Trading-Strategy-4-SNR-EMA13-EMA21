"""Read-only Entry-2 preview through fake MT5 and Qt. No execution."""
import os,sys,time
from pathlib import Path
from types import SimpleNamespace as N
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'python'),str(ROOT/'tests')]
from cc_monitor_mt5 import Monitor
from cc_s4_schedule import DashboardDraft,ScheduleStore
from test_monitor import FakeMT5
from test_entry2_rules import frames,NOW

class FakeChartMT5(FakeMT5):
    TIMEFRAME_M5=5;TIMEFRAME_H1=60
    def __init__(self):
        super().__init__();self.reads=[];self.position_calls=0
        self.frames=frames('SELL',NOW)
    def symbol_info_tick(self,name):return N(bid=2000,time=NOW)
    def symbol_info(self,name):return N(volume_min=.01,volume_max=100,volume_step=.01,currency_base='XAU',currency_profit='USD')
    def positions_get(self):self.position_calls+=1;return []
    def copy_rates_from_pos(self,sym,tf,pos,n):
        self.reads.append((sym,tf,pos,n))
        key={1:'m1',5:'m5',60:'h1'}[tf]
        return [dict(time=x[0],open=x[1],high=x[2],low=x[3],close=x[4]) for x in self.frames[key]]

def settings(path,on=True):
    d=DashboardDraft(path/'dashboard_draft.json');data=d.snapshot()
    data['pairs']['XAUUSDM']={'enabled':on,'lot':'0.01'};d.save(data)

def test_preview_reads_only_enabled_pair_and_never_sends(tmp_path,monkeypatch):
    import cc_monitor_mt5 as M
    monkeypatch.setattr(M.time,'time',lambda:NOW)
    settings(tmp_path);b=FakeChartMT5();m=Monitor(b,data_dir=str(tmp_path));s=m.status()
    preview=s['scanner'][0]['entry2_preview']
    assert preview['signal']=='SELL' and preview['order_allowed'] is False
    assert len(b.reads)==3 and not b.orders and not s['risk']['trade_on']
    assert 'STRATEGI_DAN_EKSEKUSI_BELUM_TERSEDIA' in s['scanner'][0]['preliminary_blockers']
    m.close()

def test_pair_off_or_stale_quote_does_not_read_candles(tmp_path,monkeypatch):
    import cc_monitor_mt5 as M
    monkeypatch.setattr(M.time,'time',lambda:NOW)
    settings(tmp_path,False);b=FakeChartMT5();m=Monitor(b,data_dir=str(tmp_path));s=m.status()
    assert not b.reads and s['scanner'][0]['entry2_preview']['signal'] is None
    settings(tmp_path,True);b.symbol_info_tick=lambda _:N(bid=2000,time=NOW-300)
    s=m.status();assert not b.reads and s['scanner'][0]['entry2_preview']['signal'] is None
    m.close()

def test_data_failure_never_fabricates_signal(tmp_path,monkeypatch):
    import cc_monitor_mt5 as M
    monkeypatch.setattr(M.time,'time',lambda:NOW)
    settings(tmp_path);b=FakeChartMT5();b.frames['m5']=[]
    s=Monitor(b,data_dir=str(tmp_path)).status()
    p=s['scanner'][0]['entry2_preview'];assert p['signal'] is None and not p['order_allowed']

def test_qt_shows_preview_with_simulation_label(tmp_path,monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    import cc_monitor_mt5 as M
    import cc_qtdashboard as Q
    monkeypatch.setattr(M.time,'time',lambda:NOW)
    app=QApplication.instance() or QApplication([])
    settings(tmp_path);b=FakeChartMT5();m=Monitor(b,data_dir=str(tmp_path))
    monkeypatch.setattr(Q.Dash,'_poll_loop',lambda self:None)
    monkeypatch.setattr(Q.Dash,'_tf_refresh',lambda *_:None)
    monkeypatch.setattr(Q,'DashboardDraft',lambda _:DashboardDraft(tmp_path/'dashboard_draft.json'))
    monkeypatch.setattr(Q,'ScheduleStore',lambda _:ScheduleStore(tmp_path/'schedule.json'))
    d=Q.Dash();d.active_port=8082;d._ui_engine_ok=True
    try:
        d.snap=m.status();d._apply(d.snap)
        assert d.tv.item(0,5).text()=='SELL'
        assert any('SINYAL S4 SIMULASI' in x.text() for x in d.findChildren(Q.QLabel))
        assert not b.orders
    finally:d.close();m.close()
