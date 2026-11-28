# -*- coding: utf-8 -*-
"""v4.49 (user): TATA ULANG DASHBOARD + TOOLBAR TIMEFRAME.
Tema/warna/fungsi tidak berubah. Diuji:
  1. Chart = panel PERTAMA kolom kiri + min height 280 (BESAR).
  2. ANIMASI chart (paint_rain) DIHAPUS dari paintEvent Chart.
  3. Gauge scale-aware: size=84 -> widget 84px, globe muat di dalam
     (<= widget); size=150 -> persis ukuran asli (regresi).
  4. Toolbar TF lengkap M1..MN, _set_tf memperbarui pill + tombol.
  5. _tf_refresh tanpa engine -> fallback aman (tidak crash).
  6. EngineClient.chart + endpoint /api/chart di cc_dashboard (auth).
"""
import ast
import os
import sys

PYDIR = os.path.join(os.path.dirname(__file__), "..", "python")
QT_PATH = os.path.join(PYDIR, "cc_qtdashboard.py")
CC_PATH = os.path.join(PYDIR, "cc_dashboard.py")


def _src(path=QT_PATH):
    return open(path, encoding="utf-8").read()


def _fn_src(src, name):
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(src, node)
    raise AssertionError("fungsi %s tidak ditemukan" % name)


def test_1_chart_pertama_dan_besar():
    src = _src()
    ichart = src.index("# ---- 1. CHART (BESAR, di atas) ----")
    iscan = src.index("# ---- 2. SCANNER ----")
    icf = src.index("# ---- 3. CONFLUENCE (kolom kanan, kompak) ----")
    ipos = src.index("# ---- 4. POSITIONS ----")
    assert ichart < iscan < ipos, "urutan kiri: CHART -> SCANNER -> POSITIONS"
    assert ichart < icf, "confluence setelah chart (pindah kanan)"
    assert icf > src.index("# ===== KOLOM KANAN ====="), \
        "confluence harus di blok KOLOM KANAN"
    assert "right.addWidget(p)" in src[icf:icf + 3000] or \
        src[icf:src.index("# EXECUTION LOG")].count("right.addWidget(p)") == 1, \
        "confluence di-add ke KOLOM KANAN"
    assert "setMinimumHeight(280)" in src, "chart besar (min 280px)"
    # chart di-add dgn stretch 1 (makan ruang sisa)
    seg = src[ichart:iscan]
    assert "left.addWidget(p, 1)" in seg, "chart stretch penuh di kiri"


def test_2_animasi_chart_dihapus():
    src = _src()
    chart_fn = _fn_src(src, "paintEvent")
    # ambil paintEvent MILIK class Chart (yg memuat 'menunggu data candle')
    tree = ast.parse(src)
    segs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Chart":
            for sub in ast.walk(node):
                if isinstance(sub, ast.FunctionDef) and sub.name == "paintEvent":
                    segs.append(ast.get_source_segment(src, sub))
    assert segs, "paintEvent Chart tidak ditemukan"
    assert "paint_rain" not in segs[0], \
        "ANIMASI (paint_rain) wajib dihapus dari chart (user v4.49)"
    assert "menunggu data candle" in segs[0], "paintEvent Chart utuh"


def test_3_gauge_scale_aware():
    src = _src()
    gfn = _fn_src(src, "__init__")
    # Gauge __init__ menerima size param
    tree = ast.parse(src)
    sig = None
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Gauge":
            for sub in ast.walk(node):
                if isinstance(sub, ast.FunctionDef) and sub.name == "__init__":
                    sig = sub.args
    assert sig and any(a.arg == "size" for a in sig.args), \
        "Gauge harus menerima parameter size"
    assert "self._size / 150.0" in src, "paint gauge memakai skala"
    # instantiasi nyata (offscreen): 84 utuh, 150 regresi = asli
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        sys.path.insert(0, PYDIR)
        import cc_qtdashboard as Q
        from PySide6.QtWidgets import QApplication
    except Exception:
        pytest.skip("PySide6 tidak tersedia")
    app = QApplication.instance() or QApplication([])

    class D:
        g_sc = 85
        g_disp = 85.0
        g_cc = "#2ee6a8"
    g = Q.Gauge(D(), size=84)
    assert g.width() == 84 and g.height() == 84
    assert g.gglobe.width() <= 84 and g.gglobe.height() <= 84, \
        "globe wajib muat di dalam widget (tidak terpotong)"
    assert (g.gglobe.width() - g.gglobe.height()) == 0
    g2 = Q.Gauge(D(), size=150)          # regresi ukuran asli
    assert g2.width() == 150 and g2.gglobe.width() == 108, \
        "size=150 harus persis nilai lama (150 + globe 108)"


def test_4_toolbar_tf_lengkap():
    src = _src()
    assert src.count('for tfn in ("M1", "M5", "M15", "M30", "H1", "H4",\n'
                     '                    "D1", "W1", "MN"):') == 1, \
        "toolbar TF M1..MN ada"
    assert "self.lb_chtf" in src, "pill TF aktif"
    assert "def _set_tf(self, tf):" in src, "handler klik TF"


def test_5_tf_refresh_aman_tanpa_engine():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        sys.path.insert(0, PYDIR)
        import cc_qtdashboard as Q
        from PySide6.QtWidgets import QApplication
    except Exception:
        pytest.skip("PySide6 tidak tersedia")
    app = QApplication.instance() or QApplication([])

    class FakeChart(object):
        def __init__(self):
            self.last = None

        def set_top(self, t):
            self.last = t

    class FakeClient(object):
        def chart(self, port, sym, tf):
            raise RuntimeError("engine mati")

    d = Q.Dash.__new__(Q.Dash)          # tanpa __init__ penuh (uji unit)
    d.client = FakeClient()
    d.active_port = 8081
    d.tf = "H4"
    d._tf_cache = {}
    d._tf_key = None
    d.chart = FakeChart()
    top = {"symbol": "XAUUSD", "price": 3949.1, "digits": 2,
           "ohlc": [(1, 1.0, 1.1, 0.9, 1.0), (2, 1.0, 1.1, 0.9, 1.05)]}
    d._tf_refresh(top)                  # engine mati -> TIDAK boleh crash
    assert d.chart.last["ohlc"] == []  # jangan salah label candle timeframe lain
    assert "H4 belum tersedia" in d.chart.last["chart_message"]


import pytest  # noqa: E402


def test_6_engine_client_chart_dan_rute_api():
    src = _src()
    assert "def chart(self, port, sym, tf" in src, \
        "EngineClient.chart ada"
    cc = _src(CC_PATH)
    assert "/api/chart?" in cc, "rute /api/chart di engine ada"
    assert cc.count("/api/chart?") >= 1
    seg = cc[cc.index("/api/chart?"):]
    assert 'if not self._authed()' in seg[:400], \
        "endpoint chart wajib lewat auth"
    for tf in ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN"):
        assert '"%s"' % tf in seg[:2000], "TF %s di whitelist" % tf
