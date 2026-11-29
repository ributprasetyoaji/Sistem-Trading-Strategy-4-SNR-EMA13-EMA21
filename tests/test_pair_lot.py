"""Kontrol lot di S4 kosong menolak pengaturan; switch pair tetap bekerja."""

import pytest
import json
import os
import sys
import threading
import types
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import command_center as CC  # noqa: E402
from cc_dashboard import make_server  # noqa: E402




def types_ns():
    import types
    return types.SimpleNamespace(pair_lot={}, emit_log=lambda t, m: None)






def test_endpoint_lot_ditolak_tanpa_memanggil_engine():
    import urllib.error
    class FakeCC:
        def set_pair_lot(self, *args):
            raise AssertionError("parameter lot tidak boleh diteruskan")
    srv = make_server(FakeCC(), 0, "")
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/pair_lot" % port,
            data=json.dumps({"symbol": "XAUUSD", "lot": 0.07}).encode(),
            headers={"Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as ex:
            urllib.request.urlopen(req, timeout=5)
        assert ex.value.code == 400
        assert json.loads(ex.value.read())["ok"] is False
    finally:
        srv.shutdown()
        srv.server_close()


def test_qt_panel_lot_manual_dan_post_port_benar():
    qt = open(os.path.join(os.path.dirname(__file__), "..", "python",
                           "cc_qtdashboard.py"), encoding="utf-8").read()
    # panel selalu terlihat
    assert "LOT MANUAL:" in qt
    assert "self.cmb_syms" in qt and "self.ent_lot" in qt
    assert 'QPushButton("ISI LOT LALU ENTER")' in qt
    assert "def _apply_lot" in qt and "def _set_lot_info" in qt
    assert "self.sig.lot.connect(self._set_lot_info)" in qt
    assert "lot = Signal(str, str)" in qt
    # POST hanya ke engine aktif yang sudah teridentifikasi
    assert "def _post_ports" in qt
    assert qt.count("for p in self._post_ports():") == 2   # sw+alloff
    assert "[self.active_port] if self.active_port and self._ui_engine_ok else []" in qt




def test_pairs_reset_all_off(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ns = types.SimpleNamespace(pair_sw={"BTCUSD": True, "XAUUSD": True},
                               emit_log=lambda t, m: None)
    n = CC.CommandCenter.pairs_reset_all_off(ns)
    assert n == 2 and ns.pair_sw == {}
    assert CC._load_pair_sw() == {}          # file juga dibersihkan
    # boot log menampilkan daftar pair ON (transparan)
    src = open(os.path.join(os.path.dirname(__file__), "..", "python",
                            "command_center.py"),
               encoding="utf-8").read()
    assert '"SWITCH ON: %s" % ", ".join(_on)' in src


def test_endpoint_pairs_reset_live():
    import threading, urllib.request, json as _j
    from cc_dashboard import make_server

    class FakeCC:
        version = "4.42-test"

        def __init__(self):
            self.pair_sw = {"BTCUSD": True}

        def get_status(self):
            return {"version": self.version, "scanner": [],
                    "positions": [], "mode": "S",
                    "account": {"login": 0, "server": "T"}}

        def pairs_reset_all_off(self):
            n = len(self.pair_sw)
            self.pair_sw.clear()
            return n

    cc = FakeCC()
    srv = make_server(cc, 0, "")
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/pairs_reset" % port, data=b"{}",
            headers={"Content-Type": "application/json"})
        js = _j.load(urllib.request.urlopen(req, timeout=5))
        assert js == {"ok": True, "off": 1}
    finally:
        srv.shutdown()
        srv.server_close()


def test_klik_pair_menyinkronkan_panel_lot():
    qt = open(os.path.join(os.path.dirname(__file__), "..", "python",
                           "cc_qtdashboard.py"), encoding="utf-8").read()
    assert "def _sync_lot_panel" in qt
    assert "self.cmb_syms.findText(sym)" in qt
    # dipanggil dari: klik baris biasa, toggle SW, klik tombol LOT tabel
    assert qt.count("self._sync_lot_panel(") == 2   # klik baris + SW + LOT
    assert "panel ikut pair" in qt
    # isian lot terisi nilai pair (kosong = AUTO)
    assert 'self.ent_lot.setText(("%g" % lot) if lot > 0 else "")' in qt


def test_endpoint_mutasi_get_dinonaktifkan():
    web = open(os.path.join(os.path.dirname(__file__), "..", "python",
                            "cc_dashboard.py"), encoding="utf-8").read()
    assert 'startswith("/api/pair_lot?")' in web
    assert 'startswith("/api/pair_switch?")' in web
    assert 'gunakan POST JSON' in web


def test_ui_qt_tk_web_kolom_lot():
    py = os.path.join(os.path.dirname(__file__), "..", "python")
    qt = open(os.path.join(py, "cc_qtdashboard.py"), encoding="utf-8").read()
    assert '("LOT", 56)' in qt
    assert "setCellWidget(r0, 10, lotbtn)" in qt
    assert "def _edit_lot" in qt and "lotbtn.setEnabled(self._ui_engine_ok" in qt
    assert "def pair_lot" in qt
    assert "#f0b429" in qt                      # border amber LOT
    tk = open(os.path.join(py, "cc_tkdashboard.py"), encoding="utf-8").read()
    assert '("lot", "LOT", 50)' in tk
    assert 'col == "#11"' in tk
    assert "def pair_lot" in tk
    web = open(os.path.join(py, "cc_dashboard.py"), encoding="utf-8").read()
    assert web.count("api/pair_lot") >= 1
    assert ".lotbtn" in web and "data-lot" in web
    assert "(r.lot>0?r.lot:'-')" in web
    assert 'colspan="11"' in web
