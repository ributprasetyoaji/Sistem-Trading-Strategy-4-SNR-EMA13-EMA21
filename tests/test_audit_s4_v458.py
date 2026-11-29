"""Safety regression v4.58: isolation, updates, MT4 concurrency and BAT."""
import concurrent.futures
import os
import sys
import time
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import command_center as C
import cc_selfupdate as U
import cc_broker as B
from test_mt4_bridge import FakeEA


def test_cloud_ditolak_kecuali_izin_eksplisit_dan_repo_s4(monkeypatch):
    assert not C._s4_cloud_allowed({})
    assert not C._s4_cloud_allowed({'enabled':True,'repo':'ributprasetyoaji/Sistem-Trading-Strategy-3'})
    assert not C._s4_cloud_allowed({'enabled':True})
    assert not C._s4_cloud_allowed({'enabled':False,'repo':C.S4_HISTORY_REPO})
    assert C._s4_cloud_allowed({'enabled':True,'repo':C.S4_HISTORY_REPO})
    c=C.CommandCenter.__new__(C.CommandCenter)
    c.cfg={'hist_cloud':{'enabled':True,'repo':'ributprasetyoaji/Sistem-Trading-Strategy-3'}}
    monkeypatch.setattr(C.github_hist,'resolve_token',lambda *_: 'FAKE')
    def fail(*a,**k):raise AssertionError('Tidak boleh akses cloud S3')
    monkeypatch.setattr(C.github_hist,'upload_bytes',fail)
    monkeypatch.setattr(C.github_hist,'delete_file',fail)
    monkeypatch.setattr(C.threading,'Thread',fail)
    c._cloud_autosync_tick(time.time())
    c._cloud_maybe_upload('XAUUSD',{'close':[1]},c.cfg['hist_cloud'],time.time())


@pytest.mark.parametrize('path',['python/../data/cc_state.json','python/a/../../TOKEN.txt',
 'python/..\\TOKEN.txt','python/C:/secret','python//z.py','python/cc_config.json',
 'python/TOKEN.txt','python/github_token.txt','python/.env','python/s3_state.json'])
def test_update_menolak_jalur_berbahaya_dan_config(path):
    assert not U._allowed(path)


def test_update_tidak_mengikuti_link_direktori_di_luar_root(tmp_path,monkeypatch):
    root=tmp_path/'app';outside=tmp_path/'private';root.mkdir();outside.mkdir()
    (root/'python').symlink_to(outside,target_is_directory=True)
    monkeypatch.setattr(U,'_fetch_raw',lambda *a:b'new')
    assert U.apply_updates(['python/entry.py'],root=str(root))==[]
    assert not (outside/'entry.py').exists()


def test_update_checksum_dan_download_gagal_tidak_menimpa_file(tmp_path,monkeypatch):
    root=tmp_path; (root/'python').mkdir();a=root/'python'/'a.py';b=root/'python'/'b.py'
    a.write_bytes(b'a-old');b.write_bytes(b'b-old')
    expected={'python/a.py':U.blob_sha(b'a-new'),'python/b.py':U.blob_sha(b'b-new')}
    monkeypatch.setattr(U,'_fetch_raw',lambda url,t: b'a-new' if '/a.py?' in url else b'wrong')
    with pytest.raises(ValueError):U.apply_updates(list(expected),root=str(root),expected=expected)
    assert a.read_bytes()==b'a-old' and b.read_bytes()==b'b-old'
    def fetch(url,t):
        if '/a.py?' in url:return b'a-new'
        raise OSError('jaringan putus')
    monkeypatch.setattr(U,'_fetch_raw',fetch)
    with pytest.raises(OSError):U.apply_updates(list(expected),root=str(root),expected=expected)
    assert a.read_bytes()==b'a-old' and b.read_bytes()==b'b-old'


def test_update_rollback_jika_replace_gagal(tmp_path,monkeypatch):
    (tmp_path/'python').mkdir();a=tmp_path/'python'/'a.py';b=tmp_path/'python'/'b.py'
    a.write_bytes(b'old-a');b.write_bytes(b'old-b')
    monkeypatch.setattr(U,'_fetch_raw',lambda url,t: b'new')
    old=U.os.replace;counter=[0]
    def replace(src,dst):
        counter[0]+=1
        if counter[0]==2: raise OSError('simulasi disk gagal')
        return old(src,dst)
    monkeypatch.setattr(U.os,'replace',replace)
    with pytest.raises(OSError):U.apply_updates(['python/a.py','python/b.py'],root=str(tmp_path))
    assert a.read_bytes()==b'old-a' and b.read_bytes()==b'old-b'


def test_mt4_cmd_serentak_tidak_saling_timpa(tmp_path):
    ea=FakeEA(str(tmp_path));ea.start()
    broker=B.MT4Broker({'mt4_files_dir':str(tmp_path),'mt4_timeout':2.0,'mt4_magic':777001})
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _: broker._cmd('PING'),range(20)))
        assert results == ['PONG']*20
    finally:
        ea.alive=False;ea.join(timeout=2)


def test_bat_tak_timpa_root_atau_matikan_proses_lain():
    root=Path(__file__).resolve().parents[1]
    for name in ('MULAI_SEMUA.bat','MULAI_STRATEGY_4.bat','RBT_FX_STRATEGY4.bat',
                 'RBT_FX_STRATEGY4_LANCAR.bat','UPDATE_RBT.bat'):
        text=(root/name).read_text(encoding='utf-8').lower()
        for line in text.splitlines():
            if 'robocopy ' in line:
                assert '\\python"' in line, (name,line)
            assert 'wmic process' not in line and 'taskkill /f' not in line
            assert 'stop-process' not in line
    for name in ('JALAN_SEMUA_STRATEGY4.bat','PASANG_BAT.bat','PERBAIKI_TOKEN.bat'):
        text=(root/name).read_text(encoding='utf-8').lower()
        assert 's4_safety_458' in text[:600] and 'exit /b 1' in text[:600]
    main=(root/'MULAI_SEMUA.bat').read_text(encoding='utf-8')
    assert 'S4_SAFETY_458' in main and 'set "TOKEN=%RBT_GH_TOKEN%"' in main


def test_updater_menolak_update_bersamaan(tmp_path,monkeypatch):
    monkeypatch.setattr(U,'resolve_token',lambda root:'fake')
    U._UPDATE_LOCK.acquire()
    try:
        result,error=U.run(root=str(tmp_path))
        assert result is None and 'sedang berjalan' in error
    finally:
        U._UPDATE_LOCK.release()


def test_dashboard_hanya_identitas_s4_dan_default_port_8082():
    import cc_tkdashboard as T
    assert T.PORTS == [8082]
    d = T.App.__new__(T.App) if hasattr(T, 'App') else None
    # Uji perilaku metode tanpa membuat jendela Tk.
    cls = next(v for v in vars(T).values() if isinstance(v, type) and hasattr(v, '_post_ports') and hasattr(v, '_halt_bg'))
    d = cls.__new__(cls)
    d.active_port = None
    class Client:
        def halt(self, p): raise AssertionError('tidak boleh kirim saat offline')
    d.client = Client()
    d._halt_bg()
    assert d._post_ports() == []
    d.active_port = 8082
    assert d._post_ports() == [8082]


def test_status_mengumumkan_identitas_s4(tmp_path, monkeypatch):
    from test_system_on_v456 import make_center
    c = make_center(tmp_path, monkeypatch)
    c.connect()
    assert c.get_status()['strategy_id'] == 'S4'
