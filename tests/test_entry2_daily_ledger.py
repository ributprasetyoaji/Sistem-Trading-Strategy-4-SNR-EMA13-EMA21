"""Simulation only: fake supplied P&L, not real broker history."""
from datetime import datetime,timezone,timedelta
import pytest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experimental.entry2_daily_ledger import SimulationLedger

START=datetime(2026,9,25,tzinfo=timezone(timedelta(hours=7))).timestamp()

def ledger(path,**kw):
    return SimulationLedger(path,server=kw.get('server','Demo'),login=kw.get('login','123'),currency=kw.get('currency','IDR'),magic=kw.get('magic',987))

def reference(x,**kw):
    x.set_midnight_reference(timestamp=kw.get('timestamp',START),realized=kw.get('realized',0),floating=kw.get('floating',0),complete=kw.get('complete',True),verified_midnight=kw.get('verified_midnight',True))

def obs(x,**kw):
    return x.observe(timestamp=kw.get('timestamp',START+60),realized=kw.get('realized',0),floating=kw.get('floating',0),complete=kw.get('complete',True))

def test_net_baseline_handles_overnight_and_costs(tmp_path):
    x=ledger(tmp_path/'risk.sqlite');reference(x,realized=1234000,floating=200000)
    r=obs(x,realized=1734000,floating=0)
    assert r['pnl_idr']==300000 and r['allow_entry'] and r['simulation_only'] and not r['broker_verified']

def test_latch_persists_across_restart_and_does_not_reset_on_recovery(tmp_path):
    p=tmp_path/'risk.sqlite';x=ledger(p);reference(x)
    assert obs(x,realized=-810000)['loss_latched']
    x=ledger(p);r=obs(x,timestamp=START+120,realized=100000)
    assert r['loss_latched'] and not r['allow_entry']
    with pytest.raises(ValueError,match='REFERENSI_HARI_SUDAH_ADA'):reference(x)

def test_next_day_requires_new_verified_midnight_baseline(tmp_path):
    x=ledger(tmp_path/'risk.sqlite');reference(x);obs(x,realized=-810000)
    with pytest.raises(ValueError,match='REFERENSI_00_WIB_BELUM_TERSEDIA'):obs(x,timestamp=START+86460)
    reference(x,timestamp=START+86400,realized=-810000)
    assert obs(x,timestamp=START+86460,realized=-810000)['allow_entry']

def test_missing_and_wrong_reference_or_incomplete_data_fail_closed(tmp_path):
    x=ledger(tmp_path/'risk.sqlite')
    with pytest.raises(ValueError,match='BELUM_TERSEDIA'):obs(x)
    with pytest.raises(ValueError,match='BELUM_TERVERIFIKASI'):reference(x,verified_midnight=False)
    with pytest.raises(ValueError,match='BUKAN_00_WIB'):reference(x,timestamp=START+1)
    with pytest.raises(ValueError,match='TIDAK_LENGKAP'):reference(x,complete=False)
    reference(x)
    with pytest.raises(ValueError,match='TIDAK_LENGKAP'):obs(x,complete=False)
    with pytest.raises(ValueError,match='WAKTU_INVALID'):obs(x,timestamp=float('nan'))
    obs(x,timestamp=START+120)
    with pytest.raises(ValueError,match='WAKTU_TIDAK_VALID'):obs(x,timestamp=START+60)

def test_identity_immutable(tmp_path):
    p=tmp_path/'risk.sqlite';ledger(p)
    for field,value in [('server','other'),('login','456'),('currency','USD'),('magic',988)]:
        with pytest.raises(ValueError,match='IDENTITAS_JOURNAL_BERBEDA'):ledger(p,**{field:value})

def test_usd_inclusive_threshold(tmp_path):
    x=ledger(tmp_path/'risk.sqlite',currency='USD');reference(x)
    assert not obs(x,realized='-44.999')['loss_latched']
    assert obs(x,timestamp=START+120,realized='-45')['loss_latched']

def test_symlink_rejected(tmp_path):
    p=tmp_path/'actual';ledger(p);link=tmp_path/'link';link.symlink_to(p)
    with pytest.raises(ValueError,match='JOURNAL_TIDAK_AMAN'):ledger(link)
