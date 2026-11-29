# -*- coding: utf-8 -*-
"""v4.50 (user): 5 INDIKATOR TERGAMBAR DI CHART (semua di rataan HL/2):
1. EMA13 HIJAU       -- TF M1..M30
2. EMA21 ORANGE      -- semua TF (M1 s.d. MN)
3. EMA8 HIJAU TUA    -- semua TF M1 s.d. MN
4. EMA120 MERAH TEBAL-- TF M1 s.d. MN
5. BB(20, 2.1) semua TF -- middle BIRU putus-putus, upper/lower abu tipis
"""
import ast
import json
import os
import sys

import pytest

PYDIR = os.path.join(os.path.dirname(__file__), "..", "python")
sys.path.insert(0, PYDIR)
import cc_qtdashboard as Q  # noqa: E402


def _mk_ohlc(n=90, px=100.0):
    out = []
    p = px
    for i in range(n):
        o = p
        p = p * (1 + 0.003 * ((-1) ** (i // 3)))
        c = p
        out.append((1700000000 + i * 900, o, max(o, c) * 1.001,
                    min(o, c) * 0.999, c))
    return out


# ------------------------- matematika -------------------------

def test_hl2():
    ohlc = [(0, 10.0, 12.0, 8.0, 11.0), (1, 11.0, 11.5, 10.5, 10.8)]
    assert Q._hl2(ohlc) == [10.0, 11.0]


def test_ema_seed_sma_dan_none_awal():
    vals = [1.0 + 0.1 * i for i in range(30)]
    e = Q._ema_series(vals, 13)
    assert e[:12] == [None] * 12                    # belum valid
    assert abs(e[12] - sum(vals[:13]) / 13.0) < 1e-12   # seed = SMA
    k = 2.0 / 14.0
    exp = e[12]
    exp = vals[13] * k + exp * (1.0 - k)
    assert abs(e[13] - exp) < 1e-12                 # rumus eksponensial
    assert Q._ema_series(vals[:5], 13) == [None] * 5    # data kurang


def test_bb_konstanta_dan_jendela():
    vals = [50.0] * 30
    mid, up, lo = Q._bb_series(vals, 20, 2.1)
    assert mid[:19] == [None] * 19
    assert abs(mid[19] - 50.0) < 1e-12
    assert abs(up[19] - 50.0) < 1e-12               # std = 0
    assert abs(lo[19] - 50.0) < 1e-12
    vals2 = [float(i) for i in range(40)]
    mid2, up2, lo2 = Q._bb_series(vals2, 20, 2.1)
    w = vals2[20:40]                                # jendela bar ke-39
    m = sum(w) / 20.0
    assert abs(mid2[39] - m) < 1e-9
    assert up2[39] > mid2[39] > lo2[39]
    assert abs((up2[39] - mid2[39]) - 2.1 *
               (sum((x - m) ** 2 for x in w) / 20.0) ** 0.5) < 1e-9


# ------------------------- gambar di chart -------------------------

def test_paint_gambar_semua_indikator():
    src = open(os.path.join(PYDIR, "cc_qtdashboard.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    seg = None
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Chart":
            for sub in ast.walk(node):
                if isinstance(sub, ast.FunctionDef) and sub.name == "paintEvent":
                    seg = ast.get_source_segment(src, sub)
    assert seg, "paintEvent Chart hilang"
    # semua indikator digambar dgn warna sesuai perintah user
    assert "_poly(ema13, GRN, 1)" in seg                    # 1. EMA13 hijau
    assert "_poly(ema21, _EMA21_C, 1)" in seg               # 2. EMA21 orange
    assert "_poly(ema8, _EMA8_C, 1)" in seg                 # 3. EMA8 hijau tua
    assert "_poly(ema120, RED, 3)" in seg                   # 4. EMA120 tebal
    assert "_poly(bbm, CY, 1, dashed=True)" in seg          # 5. BB mid biru
    assert "_poly(bbu, _BB_L_C, 1)" in seg                  #    upper abu
    assert "_poly(bbl, _BB_L_C, 1)" in seg                  #    lower abu
    assert Q._EMA21_C == "#ff9f2e" and Q._EMA8_C == "#128a45"
    # dihitung dari HL/2; EMA120 dan EMA8 semua TF
    assert "_hl2(ohlc)" in seg
    assert '("H1", "H4", "D1", "W1", "MN")' in seg
    assert "ema8 = _ema_series(srcv, 8)" in seg
    assert "ema8 = _ema_series(srcv, 8) if higher" not in seg
    assert "ema120 = _ema_series(srcv, 120)" in seg
    assert "ema120 = _ema_series(srcv, 120) if higher" not in seg
    assert "_ema_series(srcv, 13)" in seg
    # garis harga cyan lama diganti indikator
    assert "QPen(qcol(CY, 80), 3)" not in seg
    # BB parameter 20 / 2.1
    assert "_bb_series(srcv, 20, 2.1)" in seg


def test_render_m15_dan_h4_tanpa_crash():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(Q.QSS)
    d = Q.Dash.__new__(Q.Dash)
    d.tf = "M15"
    d.chart = _FakeChart()
    top = {"symbol": "XAUUSD", "price": 3949.1, "digits": 2,
           "sl": 3929.9, "tp": 0.0, "ohlc": _mk_ohlc(60)}
    d.chart.set_top(top)                    # M15: EMA13+21+BB digambar
    d.tf = "H4"
    top2 = {"symbol": "XAUUSD", "price": 3949.1, "digits": 2,
            "sl": 3929.9, "tp": 0.0, "ohlc": _mk_ohlc(260)}
    d.chart.set_top(top2)                   # H4: +EMA8+EMA120 digambar
    # data 2 bar saja (tepi) -> tidak crash
    top3 = {"symbol": "X", "price": 1.0, "digits": 5,
            "ohlc": _mk_ohlc(2)}
    d.chart.set_top(top3)


class _FakeChart(object):
    """Proxy utk memanggil paintEvent Chart tanpa Dash penuh."""

    def __init__(self):
        self.real = None

    def set_top(self, t):
        # render sungguhan: buat Dash chart widget minimal
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        d = _MiniDash()
        c = Q.Chart(d)
        c.resize(800, 300)
        c.set_top(t)
        c.grab()                            # render -> paintEvent jalan


class _Lbl(object):
    def setText(self, *a):
        pass

    def setStyleSheet(self, *a):
        pass


class _MiniDash(object):
    tf = "M15"

    def __getattr__(self, name):
        return _Lbl()


def test_client_chart_n500():
    src = open(os.path.join(PYDIR, "cc_qtdashboard.py"), encoding="utf-8").read()
    assert "/api/chart?sym=%s&tf=%s&n=500" in src, \
        "fetch TF meminta 500 bar (warmup EMA120)"
    cc = open(os.path.join(PYDIR, "cc_dashboard.py"), encoding="utf-8").read()
    assert 'min(int(n), 500)' in cc          # cap endpoint tetap


def test_engine_endpoint_chart_masih_auth():
    cc = open(os.path.join(PYDIR, "cc_dashboard.py"), encoding="utf-8").read()
    i = cc.index("/api/chart?")
    assert "if not self._authed()" in cc[i:i + 400]


def test_v51_bb_300_ditambahkan():
    """v4.51 (user): BB kedua periode 20 selisih 3.000 di HL/2, semua
    TF, middle biru putus-putus + upper/lower abu tipis (pita lebih
    lebar dari 2.1)."""
    src = open(os.path.join(PYDIR, "cc_qtdashboard.py"),
               encoding="utf-8").read()
    tree = ast.parse(src)
    seg = None
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Chart":
            for sub in ast.walk(node):
                if isinstance(sub, ast.FunctionDef) and \
                        sub.name == "paintEvent":
                    seg = ast.get_source_segment(src, sub)
    assert seg, "paintEvent Chart hilang"
    assert "_bb_series(srcv, 20, 3.0)" in seg        # parameter 3.0
    assert "_poly(bbm3, CY, 1, dashed=True)" in seg  # middle biru dash
    assert "_poly(bbu3, _BB_L_C, 1)" in seg          # upper abu tipis
    assert "_poly(bbl3, _BB_L_C, 1)" in seg          # lower abu tipis
    assert "bbu3, bbl3" in seg                        # range memuat pita 3.0
    # matematis: middle 3.0 == middle 2.1 (period & sumber sama)
    vals = [float(i % 17) + (i % 5) * 0.3 for i in range(60)]
    m1, u1, l1 = Q._bb_series(vals, 20, 2.1)
    m3, u3, l3 = Q._bb_series(vals, 20, 3.0)
    assert m1[19:] == m3[19:]                        # middle identik
    assert u3[39] > u1[39] and l3[39] < l1[39]       # pita 3.0 lebih lebar
    assert abs((u3[39] - m3[39]) / (u1[39] - m1[39]) -
               (3.0 / 2.1)) < 1e-9                   # rasio deviasi tepat


def test_v52_zoom_in_out():
    """v4.52 (user): chart bisa ZOOM IN / ZOOM OUT -- scroll mouse +
    tombol +/-/FIT di header; minimal 10 candle; indikator tetap
    dihitung dari data penuh (EMA/BB kontinu), hanya jendela dislice."""
    src = open(os.path.join(PYDIR, "cc_qtdashboard.py"),
               encoding="utf-8").read()
    assert "self.zoom = 1.0" in src
    assert "def wheelEvent" in src and "def _zoom_step" in src
    assert "min(12.0, max(1.0" in src            # clamp zoom 1..12x
    assert "max(10, min(total" in src           # minimal 10 candle
    # indikator dihitung SEBELUM slice (kontinu), slice hanya jendela
    assert src.index("srcv = _hl2(ohlc)") < \
        src.index("ohlc = ohlc[-vis:]")
    assert '("FIT", 0)' in src and "self.chart._zoom_step" in src
    assert "self.chart.zoom = 1.0" in src        # ganti TF = reset
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(Q.QSS)
    d = Q.Dash.__new__(Q.Dash)
    d.tf = "M15"
    d.chart = _FakeChart()
    c = Q.Chart(_MiniDash())
    assert c.zoom == 1.0
    c._zoom_step(1)
    assert abs(c.zoom - 1.25) < 1e-9             # in 1.25x per langkah
    for _ in range(30):
        c._zoom_step(1)
    assert c.zoom == 12.0                        # clamp maksimum
    c._zoom_step(-1)
    assert c.zoom < 12.0
    for _ in range(40):
        c._zoom_step(-1)
    assert c.zoom == 1.0                         # clamp minimum (fit)
    c._zoom_step(1)
    c._zoom_step(0)
    assert c.zoom == 1.0                         # FIT
    # render zoomed tidak crash + data penuh tetap tersimpan di top
    c.resize(800, 300)
    c.set_top({"symbol": "X", "price": 100.0, "digits": 2,
               "ohlc": _mk_ohlc(60)})
    c.zoom = 6.0                                 # -> 10 candle terlihat
    c.grab()
    assert len(c.top["ohlc"]) == 60              # data tak dipotong
