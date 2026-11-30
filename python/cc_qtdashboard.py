# -*- coding: utf-8 -*-
"""
RBT FX :: TRADING ALGO SYSTEM - Dashboard Qt "ROYAL OBSIDIAN" (PySide6/Qt6-C++).

Rombak total visual: obsidian gelap + emas champagne, kartu gradasi ber-glow,
segmented control, gauge emas, chart legend OHLC hover, LED radial pulse.
Sumber data: http://127.0.0.1:8082/api/status (S4).
Dependensi: PySide6-Essentials (fallback Tk: cc_tkdashboard.py).
"""
import json
import math
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, Signal, QObject, QSize
    from PySide6.QtGui import (QColor, QFont, QFontMetrics, QPainter, QPen,
                               QBrush, QLinearGradient, QRadialGradient,
                               QPainterPath, QPolygonF, QPixmap, QIcon)
    from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QLabel,
                                   QVBoxLayout, QHBoxLayout, QGridLayout,
                                   QTableWidget, QTableWidgetItem, QTextEdit,
                                   QHeaderView, QPushButton, QLineEdit,
                                   QInputDialog, QComboBox, QDialog, QMenu, QWidgetAction, QCheckBox,
                                   QScrollArea, QMessageBox,
                                   QGraphicsDropShadowEffect)
except ImportError:  # pragma: no cover
    print("PySide6 belum terpasang. Jalankan: pip install PySide6-Essentials")
    print("(dashboard lama Tk masih bisa dipakai: python cc_tkdashboard.py)")
    sys.exit(1)

# ---- palet ROYAL OBSIDIAN ---------------------------------------------------
BG = "#07070c"       # latar utama obsidian
PAN = "#0d0d15"      # panel
PAN2 = "#12121c"     # panel inset
LINE = "#23233a"     # garis
GOLD = "#e8c574"     # emas champagne
GOLD2 = "#b9954a"    # emas tua
ACC = "#2ee6a8"      # emerald data
CY = "#38c8f0"       # cyan data
GRN = "#2ee6a8"


def _rbt_self_exec(delay=1.5):
    """v3.97: muat ulang PROSES dashboard (os.execv) -- dipanggil saat
    versi engine berubah: file dashboard di disk sudah baru hasil
    self-update engine, execv memuat kode baru TANPA tutup bat
    (jendela kedip sekali, lalu hidup lagi dgn label/rule terbaru)."""
    def _go():
        import os as _os
        import sys as _sys
        import threading as _th
        import time as _t
        _t.sleep(max(0.2, float(delay)))
        _exe = _sys.executable or "pythonw"
        _os.execv(_exe, [_exe, _os.path.abspath(_sys.argv[0])]
                  + list(_sys.argv[1:]))
    threading.Thread(target=_go, daemon=True).start()


RED = "#ff4d6a"
AMBER = "#ffc857"
VIO = "#b78cff"
TX = "#f0f1fa"       # teks utama
DIM = "#8a8fa8"      # teks redup
DIM2 = "#3c4059"     # garis redup
TAPE_BG = "#0b0b12"

PORTS = [8082]

CAT_GOLD = {"XAUUSD", "XAGUSD", "GOLD", "SILVER", "XAUUSDM", "XAGUSDM"}
CAT_FOREX = {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCHF",
             "USDCAD", "EURJPY", "GBPJPY", "AUDJPY", "EURGBP"}
CAT_CRYPTO = {"BTCUSD", "ETHUSD", "BTCUSDM", "ETHUSDM", "BTCEUR", "ETHEUR"}
CAT_INDEX = {"NAS100", "US30", "SPX500", "GER40", "JP225", "NAS100M", "US500",
             "UK100", "AUS200", "UT100", "USTEC"}
CAT_COMM = {"USOIL", "XTIUSD", "XBRUSD", "USOILM", "UKOIL", "NGAS", "XPTUSD",
            "XPDUSD"}

_RX_GOLD = re.compile(r"^(XAU|XAG|GOLD|SILVER|XPT)")
_RX_CRY = re.compile(r"^(BTC|ETH|SOL|XRP|LTC|DOGE|ADA|XLM|BCH|DOT|LINK)")
_RX_IDX = re.compile(r"(NAS|USTEC|US100|US30|US500|GER|DAX|UK100|FTSE|JP225|NIKKEI|HK50|AUS200|SPX)")
_RX_COM = re.compile(r"(OIL|WTI|BRENT|XBR)")
_TAB_CAT = {"GOLD/SILVER": "GOLD"}   # v4.32: label tombol tab -> kategori cat_of
# v4.36 (user): tombol SW ber-BORDER -- ON hijau, OFF merah
_SW_ON = ("QPushButton{background:#0d3b22;color:#3ddc84;"
          "border:1px solid #22c55e;border-radius:4px;"
          "font-size:7pt;font-weight:800;padding:1px 6px;}")
_SW_OFF = ("QPushButton{background:#3b0d14;color:#ff6b7a;"
           "border:1px solid #ff4d5e;border-radius:4px;"
           "font-size:7pt;font-weight:800;padding:1px 6px;}")
_LOT_QSS = ("QPushButton{background:rgba(240,180,41,0.10);color:#ffd270;"
            "border:1px solid #f0b429;border-radius:4px;"
            "font-size:7pt;font-weight:800;padding:1px 6px;}"
            "QPushButton:disabled{background:#0a0f1e;color:#8a92b8;"
            "border:1px solid #243057;}")

def cat_of(sym):
    s0 = (sym or "").upper()
    if s0 in CAT_GOLD: return "GOLD"
    if s0 in CAT_FOREX: return "FOREX"
    if s0 in CAT_CRYPTO: return "CRYPTO"
    if s0 in CAT_INDEX: return "INDEX"
    if s0 in CAT_COMM: return "COMMODITY"
    # v4.32: nama broker apapun tetap tergrup benar (GOLD.a, XAUUSD.r, ...)
    if _RX_GOLD.match(s0): return "GOLD"
    if _RX_CRY.match(s0): return "CRYPTO"
    if _RX_IDX.search(s0): return "INDEX"
    if _RX_COM.search(s0): return "COMMODITY"
    return "FOREX"


def fmt(v, d=2):
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = 0.0
    s0 = "%.*f" % (d, abs(v))
    ip, _, op = s0.partition(".")
    ip = "".join(("," if i and (len(ip) - i) % 3 == 0 else "") + c
                 for i, c in enumerate(ip))
    return ("-" if v < 0 else "") + ip + (("." + op) if op else "")


def mn(v, ccy):
    a = abs(float(v or 0))
    return fmt(a, 0 if a >= 1000 else 2) + " " + ccy


def col_for(v):
    return GRN if float(v or 0) >= 0 else RED


def word_for(key, side, v):
    # Tidak menampilkan bias atau sinyal dari parameter strategi lama.
    return "-"


CF_NAMES = [("structure", "MARKET STRUCTURE"), ("liquidity", "LIQUIDITY (SMC)"),
            ("trend", "TREND FILTER"), ("momentum", "MOMENTUM"),
            ("volume", "VOLUME"), ("orderflow", "ORDER FLOW")]

LOG_TAG_COL = {"BUY": GRN, "SELL": RED, "CLOSE": CY, "TP": GRN, "SL": RED,
               "HALT": RED, "RESUME": GRN, "ERROR": RED, "WARN": AMBER,
               "PROTECT": RED, "GUARD": AMBER, "INFO": "#9aa2c8",
               "OPEN": CY, "TRAIL": VIO, "SCAN": DIM}

SESSIONS_HRS = {"SYDNEY": (21, 6), "TOKYO": (0, 9), "LONDON": (7, 16),
                "NEW YORK": (12, 21)}

SANS = "'Segoe UI','DejaVu Sans',sans-serif"
MONO = "'Consolas','DejaVu Sans Mono',monospace"

QSS = """
QWidget { background-color: %s; color: %s; font-family: %s; }
QFrame#panel { background-color: %s; border: 1px solid %s; border-radius: 10px; }
QFrame#chip { background-color: qlineargradient(y1:0,y2:1,stop:0 #17172a,
  stop:1 #0e0e18); border: 1px solid %s; border-radius: 11px; }
QLabel#chipt { color: %s; font-size: 6pt; font-weight: 600;
  background: transparent; }
QLabel#chipv { color: %s; font-size: 8pt; font-weight: bold;
  background: transparent; font-family: %s; }
QTableWidget { background-color: transparent; color: %s; gridline-color: %s;
  border: none; font-size: 8pt; font-family: %s;
  alternate-background-color: #101019; }
QHeaderView::section { background-color: #10101a; color: %s; border: none;
  border-bottom: 1px solid %s; font-size: 7pt; font-weight: bold;
  padding: 3px; font-family: %s; }
QTableWidget::item:selected { background: %s; color: #101014; }
QTextEdit { background-color: %s; border: none; font-size: 8pt;
  font-family: %s; }
QPushButton#tabbtn { background: transparent; color: %s;
  border: 1px solid transparent; border-radius: 9px; padding: 2px 10px;
  font-size: 7pt; font-weight: bold; }
QPushButton#tabbtn:checked { background-color: %s; color: #14140c;
  border: 1px solid %s; }
QPushButton#topmenu { background: #46464d; color: #ffffff;
  border: 1px solid #66666e; border-radius: 6px; padding: 3px 7px;
  font-size: 7pt; font-weight: bold; }
QPushButton#topmenu:hover { background: #595962; }
QPushButton#topmenu::menu-indicator { image: none; width: 0px; }
QMenu#headerpopup { background: #11131c; color: #f0f1fa;
  border: 1px solid #a58748; border-radius: 8px; padding: 4px; }
QFrame#popuprow { background: #171923; border: 1px solid #292b39;
  border-radius: 5px; }
QPushButton#haltbtn { background-color: qlineargradient(y1:0,y2:1,
  stop:0 #40141e, stop:1 #220b11); color: %s;
  border: 2px solid #d24e61; border-radius: 11px; padding: 2px 6px;
  font-size: 9pt; font-weight: bold; }
QPushButton#haltbtn[hstate="on"] { background-color: qlineargradient(y1:0,y2:1,
  stop:0 #11512f, stop:1 #072619); color: #a9ffcf;
  border: 2px solid #39e695; }
QPushButton#haltbtn[hstate="offline"] { background: #242632; color: #c4c6d2;
  border: 2px solid #666b7c; }
QPushButton#haltbtn:disabled { color: #a8adba; }
QLineEdit { background-color: %s; color: %s; border: 1px solid %s;
  border-radius: 6px; font-size: 8pt; padding: 2px 6px; font-family: %s; }
QScrollBar:vertical { background: transparent; width: 6px; }
QScrollBar::handle:vertical { background: %s; border-radius: 3px;
  min-height: 20px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 6px; }
QScrollBar::handle:horizontal { background: %s; border-radius: 3px;
  min-width: 20px; }
""" % (BG, TX, SANS, PAN, LINE, LINE, DIM, TX, MONO, TX, DIM2, MONO, GOLD,
       GOLD2, MONO, GOLD, TAPE_BG, MONO, DIM, GOLD, GOLD2, RED, PAN2, TX,
       LINE, MONO, DIM2, DIM2)


def mix(c1, c2, t):
    a, b = QColor(c1), QColor(c2)
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


def qcol(name, alpha=255):
    c = QColor(name)
    c.setAlpha(alpha)
    return c


def mono(pt, bold=False):
    f = QFont("Consolas", pt)
    f.setStyleHint(QFont.Monospace)
    f.setBold(bold)
    return f


def sans(pt, bold=False):
    f = QFont("Segoe UI", pt)
    f.setStyleHint(QFont.SansSerif)
    if bold:
        f.setBold(True)
        f.setWeight(QFont.DemiBold)
    return f


# ------------------------------------------------------------- klient -------
class EngineClient(object):
    """Klien HTTP engine lokal (cookie password didukung)."""

    _opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def __init__(self):
        self.cookie = ""

    def _get(self, port, path, timeout=2.5):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path))
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        try:
            with self._opener.open(req, timeout=timeout) as r:
                sc = r.headers.get("Set-Cookie")
                if sc:
                    self.cookie = sc.split(";")[0].strip()
                return r.read().decode("utf-8", "ignore"), r.code
        except urllib.error.HTTPError as e:
            if e.headers.get("Set-Cookie"):
                self.cookie = e.headers.get("Set-Cookie").split(";")[0].strip()
            return e.read().decode("utf-8", "ignore"), e.code
        except Exception:
            return "", 0

    def _post(self, port, path, obj, timeout=3.0):
        req = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (port, path),
            data=json.dumps(obj).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        try:
            with self._opener.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore"), r.status
        except urllib.error.HTTPError as e:
            return e.read().decode("utf-8", "ignore"), e.code
        except Exception:
            return "", 0

    def chart(self, port, sym, tf, timeout=3.0):
        """v4.49/50: candle ASLI per timeframe (M1..MN) dari engine;
        n=500 utk warmup EMA120 pada semua timeframe M1 sampai MN."""
        body, code = self._get(port, "/api/chart?sym=%s&tf=%s&n=500"
                               % (sym, tf), timeout=timeout)
        return body, code

    def pair_switch(self, port, sym, on):
        """v4.34: toggle switch ON/OFF per pair di engine."""
        return self._post(port, "/api/pair_switch",
                          {"symbol": sym, "on": bool(on)})

    def pair_lot(self, port, sym, lot):
        """Kompatibilitas: parameter lot tidak tersedia."""
        return "", 0

    def pairs_reset(self, port):
        """v4.42: matikan SEMUA switch pair."""
        return self._post(port, "/api/pairs_reset", {})

    def status(self, port):
        body, code = self._get(port, "/api/status")
        if code != 200:
            return {"error": "auth" if code == 401 else "offline"}
        try:
            return json.loads(body)
        except ValueError:
            return {"error": "offline"}

    def login(self, port, password):
        data = urllib.parse.urlencode({"password": password or ""}).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/login" % port,
                                     data=data, method="POST")
        try:
            with self._opener.open(req, timeout=2.5) as r:
                sc = r.headers.get("Set-Cookie")
                if sc:
                    self.cookie = sc.split(";")[0].strip()
                return True
        except Exception:
            return False

    def halt(self, port):
        req = urllib.request.Request("http://127.0.0.1:%d/api/halt" % port,
                                     data=b"", method="POST")
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        try:
            with self._opener.open(req, timeout=2.5) as r:
                return r.code == 200
        except Exception:
            return False

    def update_engine(self, port):
        """v3.xx REFRESH: POST /api/update (self-update + restart)."""
        req = urllib.request.Request("http://127.0.0.1:%d/api/update" % port,
                                     data=b"", method="POST")
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        try:
            with self._opener.open(req, timeout=60) as r:
                return r.code == 200
        except Exception:
            return False


class Sig(QObject):
    data = Signal(dict)
    lot = Signal(str, str)   # v4.38: pesan feedback set lot/switch
    halt_done = Signal(bool)
    lot_draft_done = Signal(dict)
    telegram_done = Signal(dict)
    telegram_status = Signal(dict)


# -------------------------------------------------- widget custom -----------
class Crown(QWidget):
    """Mahkota emas bergradasi dengan glow."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(58, 34)
        gl = QGraphicsDropShadowEffect(self)
        gl.setColor(qcol(GOLD, 140))
        gl.setBlurRadius(14)
        gl.setOffset(0, 0)
        self.setGraphicsEffect(gl)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 2, 0, 28)
        grad.setColorAt(0.0, QColor("#f6dfa8"))
        grad.setColorAt(0.5, QColor(GOLD))
        grad.setColorAt(1.0, QColor(GOLD2))
        p.setPen(QPen(QColor("#7a5f26"), 1))
        p.setBrush(QBrush(grad))
        p.drawPolygon(QPolygonF([QPointF(9, 21), QPointF(9, 10),
                                 QPointF(18, 15), QPointF(29, 3),
                                 QPointF(40, 15), QPointF(49, 10),
                                 QPointF(49, 21)]))
        p.drawRect(9, 22, 40, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor("#fff6d8")))
        p.drawEllipse(QPointF(29, 6), 2.2, 2.2)
        for x0, c0 in ((13, RED), (27, CY), (41, GRN)):
            p.setBrush(QBrush(QColor(c0)))
            p.drawRect(x0, 23, 3, 3)


class GoldText(QWidget):
    """Teks brand emas bergradasi."""

    def __init__(self, txt, pt):
        super().__init__()
        self.txt = txt
        self.pt = pt
        f = QFont("Segoe UI", pt)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        self._f = f
        self.setFixedHeight(pt + 14)
        fm = QFontMetrics(f)
        self.setFixedWidth(fm.horizontalAdvance(txt) + 8)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0.0, QColor("#f6dfa8"))
        grad.setColorAt(0.55, QColor(GOLD))
        grad.setColorAt(1.0, QColor("#9c7c38"))
        p.setFont(self._f)
        p.setPen(QPen(grad, 1))
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignHCenter, self.txt)


class HeaderOrnament(QWidget):
    """Ornamen garis dekoratif statis; bukan harga/indikator pasar."""
    def __init__(self):
        super().__init__()
        self.setMinimumWidth(0)
        self.setMinimumHeight(20)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setToolTip("Ornamen dekoratif, bukan data harga")

    def paintEvent(self, _event):
        w, h = self.width(), self.height()
        if w < 40:
            return
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(qcol(GOLD2, 70), 1))
        p.drawLine(QPointF(5,h*0.76),QPointF(w-5,h*0.76))
        xy=((0.00,0.65),(0.16,0.65),(0.22,0.47),(0.30,0.60),
            (0.38,0.39),(0.46,0.52),(0.54,0.31),(0.62,0.48),
            (0.70,0.27),(0.78,0.43),(0.86,0.33),(0.93,0.46),(1.0,0.46))
        p.setPen(QPen(qcol(GOLD, 95),1.2))
        p.drawPolyline(QPolygonF([QPointF(5+(w-10)*x,h*y) for x,y in xy]))
        p.end()


class GlobeCyber(QWidget):
    """BOLA DUNIA CYBER: wireframe globe berputar (gaya hacker net).

    - meridian + paralel dirotasi 3D (yaw terus + tilt), proyeksi
      orthographic; sisi belakang lebih redup (depth fade);
    - blip data (titik kota) berkedip di permukaan;
    - garis scan vertikal menyapu -- kesan terminal cyber.
    Murni QPainter, tanpa gambar/aset eksternal."""

    def __init__(self, parent=None, size=58, opacity=1.0, disk=False):
        super().__init__(parent)
        import math as _m
        self._m = _m
        self.setFixedSize(size, size)
        self._opacity = opacity
        self._disk = disk         # True = cakram solid (badge utuh)
        self._t = 0.0
        self._segs = self._build_segments()
        self._blips = [(18.0, 106.0), (48.8, 2.3), (-6.2, 106.8),
                       (35.7, 139.7), (-34.6, -58.4), (1.35, 103.8),
                       (25.0, 55.2), (40.7, -74.0)]
        from PySide6.QtCore import QTimer
        tim = QTimer(self)
        tim.timeout.connect(self._tick)
        tim.start(40)

    def _build_segments(self):
        m = self._m
        segs = []
        for lat in (-60, -40, -20, 0, 20, 40, 60):
            la = m.radians(lat)
            r, y = m.cos(la), m.sin(la)
            segs.append([(r * m.cos(m.radians(a)), y,
                          r * m.sin(m.radians(a))) for a in range(0, 361, 10)])
        for lon in range(0, 180, 20):
            lo = m.radians(lon)
            segs.append([(m.sin(m.radians(a)) * m.cos(lo),
                          m.cos(m.radians(a)),
                          m.sin(m.radians(a)) * m.sin(lo))
                         for a in range(0, 361, 10)])
        return segs

    def _tick(self):
        self._t = (self._t + 1.0) % 9999.0
        self.update()

    def _rot(self, p, cy, sy, cp, sp):
        x, y, z = p
        x2 = x * cy + z * sy
        z2 = -x * sy + z * cy
        y2 = y * cp - z2 * sp
        z3 = y * sp + z2 * cp
        return x2, y2, z3

    def paintEvent(self, ev):
        from PySide6.QtGui import QPainter, QPen, QColor, QBrush
        from PySide6.QtCore import QPointF, Qt
        m = self._m
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setOpacity(self._opacity)
        w, h = self.width(), self.height()
        if self._disk:
            # cakram solid: globe UTUH di depan -- garis tabel tidak bisa
            # memotongnya (mode badge, terang penuh tanpa transparan)
            p.setPen(QPen(QColor(46, 230, 168, 110), 1.2))
            p.setBrush(QBrush(QColor(10, 11, 20)))
            p.drawEllipse(QPointF(w / 2.0, h / 2.0), w / 2.0 - 1.0,
                          h / 2.0 - 1.0)
        cx, cy = w / 2.0, h / 2.0
        R = min(w, h) / 2.0 - 2.0
        yaw = self._t * 0.024
        tilt = -0.32
        cyw, syw = m.cos(yaw), m.sin(yaw)
        cp, sp = m.cos(tilt), m.sin(tilt)
        # glow lingkaran luar
        p.setPen(QPen(QColor(46, 230, 168, 70), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R + 1.0, R + 1.0)
        p.setPen(QPen(QColor(0, 224, 255, 28), 1.0))
        p.drawEllipse(QPointF(cx, cy), R + 3.5, R + 3.5)
        # wireframe: tiap ruas kecil diberi warna sesuai kedalaman
        for seg in self._segs:
            prev = None
            for pt in seg:
                x, y, z = self._rot(pt, cyw, syw, cp, sp)
                sx, sy = cx + x * R, cy - y * R
                if prev is not None:
                    d = (z + prev[2]) * 0.5
                    a = int(60 + 165 * max(0.0, (d + 1.0) * 0.5))
                    col = QColor(0, int(200 + 30 * d), int(120 + 60 * d), a) \
                        if False else QColor(46, 230, 168, a)
                    p.setPen(QPen(col, 1.0))
                    p.drawLine(QPointF(prev[0], prev[1]), QPointF(sx, sy))
                prev = (sx, sy, z)
        # blip kota: titik berkedip di sisi depan
        for i, (la, lo) in enumerate(self._blips):
            lar, lor = m.radians(la), m.radians(lo + self._t * 1.4)
            x0 = m.cos(lar) * m.cos(lor)
            z0 = m.cos(lar) * m.sin(lor)
            y0 = m.sin(lar)
            x, y, z = self._rot((x0, y0, z0), cyw, syw, cp, sp)
            if z <= 0.05:
                continue
            blink = 0.55 + 0.45 * m.sin(self._t * 0.25 + i * 1.7)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor(0, 224, 255, int(230 * blink))))
            r = 1.1 + 0.8 * blink
            p.drawEllipse(QPointF(cx + x * R, cy - y * R), r, r)
        # garis scan vertikal
        sxp = (self._t * 2.3) % (w + 18.0) - 9.0
        p.setPen(QPen(QColor(46, 230, 168, 46), 2.0))
        p.drawLine(QPointF(sxp, 2.0), QPointF(sxp, h - 2.0))
        p.end()


class HeroBar(QFrame):
    """Topbar gradient dengan garis emas bawah."""

    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.setFixedHeight(78)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0.0, QColor("#161624"))
        grad.setColorAt(1.0, QColor("#0b0b13"))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1,
                                 self.height() - 1), 10, 10)
        g2 = QLinearGradient(0, 0, self.width(), 0)
        g2.setColorAt(0.0, qcol(GOLD2, 40))
        g2.setColorAt(0.5, QColor(GOLD))
        g2.setColorAt(1.0, qcol(GOLD2, 40))
        p.fillRect(QRectF(10, self.height() - 2, self.width() - 20, 1), g2)


class Divider(QWidget):
    """Garis emas simetris di bawah hero."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(3)

    def paintEvent(self, _e):
        p = QPainter(self)
        w = self.width()
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0.0, qcol(GOLD, 0))
        g.setColorAt(0.2, qcol(GOLD2, 130))
        g.setColorAt(0.5, QColor(GOLD))
        g.setColorAt(0.8, qcol(GOLD2, 130))
        g.setColorAt(1.0, qcol(GOLD, 0))
        p.fillRect(QRectF(0, 1, w, 1), QBrush(g))


RAIN_CHARS = "\uFF71\uFF72\uFF73\uFF74\uFF75\uFF76\uFF77\uFF78\uFF79" \
    "\uFF7a0123456789ABCDEF<>/#$%&@*"


def paint_rain(p, w, h, alpha=24):
    """Hujan digital phospor hijau (deterministik, tanpa state)."""
    t = time.time()
    p.setFont(mono(7))
    colw = 11
    ncol = int(w / colw) + 1
    for ci in range(ncol):
        seed = (ci * 97) % 211
        speed = 40 + (seed * 13) % 90
        x = ci * colw + 3
        span = h + 120
        head = (seed * 53 + t * speed) % span - 60
        for k in range(0, 110, 12):
            y = head - k
            if y < 8 or y > h - 2:
                continue
            ch = RAIN_CHARS[(seed * 31 + k * 7) % len(RAIN_CHARS)]
            if k == 0:
                p.setPen(qcol(ACC, min(255, alpha + 60)))
            else:
                p.setPen(qcol(ACC, max(0, alpha - k)))
            p.drawText(QPointF(x, y), ch)


class Panel(QFrame):
    """Panel obsidian dengan tepi gradient halus (opsi matrix rain)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.rain = False

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        gb = QLinearGradient(0, 0, 0, self.height())
        gb.setColorAt(0.0, QColor("#101019"))
        gb.setColorAt(1.0, QColor("#0c0c14"))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(gb))
        p.drawRoundedRect(r, 10, 10)
        gl = QLinearGradient(0, 0, self.width(), 0)
        gl.setColorAt(0.0, qcol(GOLD2, 0))
        gl.setColorAt(0.5, qcol(GOLD2, 90))
        gl.setColorAt(1.0, qcol(GOLD2, 0))
        p.setBrush(QBrush(gl))
        p.drawRoundedRect(QRectF(8, 0.5, self.width() - 16, 1), 0, 0)
        if self.rain:
            paint_rain(p, self.width(), self.height(), 16)


class Scanlines(QWidget):
    """Overlay garis CRT halus di seluruh jendela."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.raise_()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(QPen(qcol("#54ffa9", 9), 1))
        y = 0
        while y < self.height():
            p.drawLine(0, y, self.width(), y)
            y += 3


class SessionProgress(QWidget):
    """Progres jendela UTC indikatif, tanpa implikasi pasar broker buka."""
    def __init__(self):
        super().__init__()
        self.fraction = 0.0
        self.setFixedHeight(6)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_fraction(self, fraction):
        self.fraction = min(1.0, max(0.0, float(fraction)))
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen);p.setBrush(QColor("#2d3040"))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 3, 3)
        if self.fraction > 0:
            p.setBrush(QColor(GRN))
            p.drawRoundedRect(QRectF(0, 0, self.width() * self.fraction,
                                     self.height()), 3, 3)
        p.end()


class SessionCompact(QWidget):
    """Panel informasi sesi: UTC tetap; status hanya indikatif."""
    def __init__(self, dash):
        super().__init__()
        self.dash = dash
        self.setFixedWidth(360)
        layout=QVBoxLayout(self);layout.setContentsMargins(14,10,14,12);layout.setSpacing(6)
        _popup_heading(layout, "session", "SESION MARKET", "Informasi Sesi Pasar")
        self.time_label=_popup_text("WIB SEKARANG: --:--", 8, GOLD, True)
        layout.addWidget(self.time_label)
        self.rows={}
        for name in ("SYDNEY", "TOKYO", "LONDON", "NEW YORK"):
            box=QFrame();box.setObjectName("popuprow")
            outer=QVBoxLayout(box);outer.setContentsMargins(10,7,10,8);outer.setSpacing(6)
            row=QHBoxLayout();row.setSpacing(9)
            row.addWidget(InfoIcon("clock", 24))
            row.addWidget(_popup_text(name, 9, TX, True),1)
            status=_popup_text("--", 8, DIM, True, True);status.setMinimumWidth(70)
            row.addWidget(status);outer.addLayout(row)
            bar=SessionProgress();outer.addWidget(bar)
            layout.addWidget(box);self.rows[name]=(status,bar)
        layout.addSpacing(3);layout.addWidget(_popup_divider());layout.addSpacing(2)
        note=_popup_text("JADWAL UTC INDIKATIF · TANPA DST / LIBUR BROKER",7,DIM,False,True)
        note.setWordWrap(True);layout.addWidget(note)
        info=_popup_text("BUKAN STATUS PASAR BROKER", 7, DIM, False, True)
        layout.addWidget(info)
        self.refresh()

    def refresh(self):
        displayed_time = None
        for name, (status, bar) in self.rows.items():
            op, txt = self.dash.sess_info.get(name, (None, "OFFLINE"))
            if op is True:
                fg,bg,word="#071811","#2ee6a8","OPEN"
                a,z=SESSIONS_HRS[name]
                duration=(z-a) % 24
                elapsed=(self.dash.hr-a) % 24
                fraction=elapsed / float(duration) if duration and elapsed < duration else 0.0
            elif op is False:
                fg,bg,word="#e6e8f0","#555968","CLOSED"
                fraction=0.0
            else:
                fg,bg,word="#e6e8f0","#555968","--"
                fraction=0.0
            status.setText(word)
            status.setStyleSheet("color:%s;background:%s;border-radius:7px;font-size:8pt;"
                                 "font-weight:bold;padding:3px 7px;" % (fg,bg))
            bar.set_fraction(fraction)
            if op is not None and txt:
                displayed_time=txt
        self.time_label.setText("WIB SEKARANG: %s" % (displayed_time or "--:--"))


class Aurora(QWidget):
    """Garis emas dengan 'komet' emerald yang bergerak halus."""

    def __init__(self, dash):
        super().__init__()
        self.dash = dash
        self.setFixedHeight(2)

    def paintEvent(self, _e):
        p = QPainter(self)
        w = self.width()
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0.0, qcol(GOLD, 0))
        g.setColorAt(0.2, qcol(GOLD2, 110))
        g.setColorAt(0.5, qcol(GOLD, 180))
        g.setColorAt(0.8, qcol(GOLD2, 110))
        g.setColorAt(1.0, qcol(GOLD, 0))
        p.fillRect(QRectF(0, 1, w, 1), QBrush(g))
        ph = self.dash.aurora_ph
        cx = ph * (w * 1.3) - w * 0.15
        c = QLinearGradient(cx - w * 0.12, 0, cx + w * 0.12, 0)
        c.setColorAt(0.0, qcol(ACC, 0))
        c.setColorAt(0.5, qcol(ACC, 210))
        c.setColorAt(1.0, qcol(ACC, 0))
        p.fillRect(QRectF(0, 0, w, 3), QBrush(c))


class Kicker(QWidget):
    """Garis kecil emas vertikal untuk judul section."""

    def __init__(self, col=GOLD):
        super().__init__()
        self.col = col
        self.setFixedSize(3, 12)

    def paintEvent(self, _e):
        p = QPainter(self)
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0.0, qcol(self.col, 60))
        g.setColorAt(1.0, QColor(self.col))
        p.fillRect(self.rect(), QBrush(g))


class Tape(QWidget):
    def __init__(self, dash):
        super().__init__()
        self.dash = dash
        self.setFixedHeight(20)
        self.off = 0
        self._t = QTimer(self)
        self._t.timeout.connect(self._tick)
        self._t.start(55)

    def _tick(self):
        self.off -= 1
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(TAPE_BG))
        segs = self.dash.tape_segs
        if not segs:
            p.setFont(mono(8))
            p.setPen(QColor(DIM2))
            p.drawText(8, 15, "menunggu data scanner...")
            return
        fb = mono(9, True)
        f = mono(9)
        p.setFont(fb)
        fm = p.fontMetrics()
        p.setFont(f)
        fm2 = p.fontMetrics()
        widths = []
        pw = 0
        for sym, px, ar, pct, _c in segs:
            w0 = fm.horizontalAdvance(sym) + 8
            w0 += fm2.horizontalAdvance(px) + 8
            w0 += fm2.horizontalAdvance(ar + " " + pct) + 8
            w0 += fm2.horizontalAdvance("\u25c6") + 14
            widths.append(w0)
            pw += w0
        if pw <= 0:
            return
        if self.off < -pw:
            self.off = 0
        x0 = self.off
        guard = 0
        while x0 < self.width() and guard < 4:
            guard += 1
            x = x0
            for i0, (sym, px, ar, pct, c0) in enumerate(segs):
                if x + widths[i0] > 0 and x < self.width():
                    p.setFont(fb); p.setPen(QColor(GOLD))
                    p.drawText(x, 15, sym)
                    w1 = fm.horizontalAdvance(sym) + 8
                    p.setFont(f); p.setPen(QColor(TX))
                    p.drawText(x + w1, 15, px)
                    w2 = fm2.horizontalAdvance(px) + 8
                    p.setPen(QColor(c0))
                    p.drawText(x + w1 + w2, 15, ar + " " + pct)
                    w3 = fm2.horizontalAdvance(ar + " " + pct) + 8
                    p.setPen(qcol(GOLD2, 150))
                    p.drawText(x + w1 + w2 + w3, 14, "\u25c6")
                x += widths[i0]
            x0 += pw


class Spark(QWidget):
    """Sparkline emas utk kartu EQUITY."""

    def __init__(self, dash):
        super().__init__()
        self.dash = dash
        self.setFixedHeight(10)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hh = self.dash.eq_hist
        if len(hh) < 2:
            return
        lo0, hi0 = min(hh), max(hh)
        if hi0 - lo0 < 1e-9:
            lo0, hi0 = lo0 - 1, hi0 + 1
        w, h = self.width(), self.height()
        path = QPainterPath()
        for i0, v0 in enumerate(hh):
            x0 = w * i0 / (len(hh) - 1.0)
            y0 = h - 1 - (h - 2) * (v0 - lo0) / (hi0 - lo0)
            if i0 == 0:
                path.moveTo(x0, y0)
            else:
                path.lineTo(x0, y0)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(qcol(GOLD, 70), 3))
        p.drawPath(path)
        p.setPen(QPen(QColor(GOLD), 1))
        p.drawPath(path)


class Card(QFrame):
    """Kartu mewah: gradasi + tepi gradient + gloss + glow."""

    def __init__(self, ic, title, acc, dash):
        super().__init__()
        self.acc = acc
        self.setMinimumHeight(58)
        gl = QGraphicsDropShadowEffect(self)
        gl.setColor(qcol(acc, 60))
        gl.setBlurRadius(14)
        gl.setOffset(0, 0)
        self.setGraphicsEffect(gl)
        self.glow = gl
        self.flash = 0.0
        self.hover = False
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(8, 4, 8, 5)
        self.v.setSpacing(0)
        top = QHBoxLayout()
        top.setSpacing(5)
        icf = QLabel(ic)
        icf.setFixedSize(17, 17)
        icf.setAlignment(Qt.AlignCenter)
        icf.setStyleSheet(
            "color:%s;font-size:8.5pt;background:%s;border-radius:5px;"
            % (acc, mix(BG, acc, 0.22).name()))
        top.addWidget(icf)
        tt = QLabel(title)
        f = sans(7, True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        tt.setFont(f)
        tt.setStyleSheet("color:%s;font-size:6.5pt;font-weight:bold;"
                         "background:transparent;"
                         % mix(TX, DIM, 0.35).name())
        top.addWidget(tt)
        top.addStretch(1)
        self.v.addLayout(top)
        self.val = QLabel("-")
        self.val.setFont(mono(10, True))
        self.val.setStyleSheet("color:%s;background:transparent;" % acc)
        self.v.addWidget(self.val)
        self.sub = QLabel("")
        self.sub.setFont(sans(6))
        self.sub.setStyleSheet("color:%s;font-size:6.5pt;"
                               "background:transparent;"
                               % mix(TX, DIM2, 0.4).name())
        self.v.addWidget(self.sub)
        self.spark = Spark(dash) if title == "EQUITY" else None
        if self.spark:
            self.v.addWidget(self.spark)
        self.barw = _Bar(self, acc)
        self.v.addWidget(self.barw)

    def enterEvent(self, _e):
        self.hover = True

    def leaveEvent(self, _e):
        self.hover = False

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        gb = QLinearGradient(0, 0, 0, self.height())
        gb.setColorAt(0.0, mix(BG, self.acc, 0.16))
        gb.setColorAt(1.0, mix(BG, self.acc, 0.05))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(gb))
        p.drawRoundedRect(r, 9, 9)
        gbord = QLinearGradient(0, 0, self.width(), self.height())
        gbord.setColorAt(0.0, mix(BG, self.acc, 0.22))
        gbord.setColorAt(0.5, mix(BG, self.acc, 0.60))
        gbord.setColorAt(1.0, mix(BG, self.acc, 0.22))
        p.setPen(QPen(QBrush(gbord), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 9, 9)
        p.setPen(QPen(qcol("#ffffff", 14), 1))
        p.drawLine(12, 1, self.width() - 12, 1)


class _Bar(QWidget):
    """Strip bawah kartu."""

    def __init__(self, _parent, acc):
        super().__init__()
        self.acc = acc
        self.setFixedHeight(2)

    def paintEvent(self, _e):
        p = QPainter(self)
        w = self.width()
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0.0, qcol(self.acc, 40))
        g.setColorAt(0.5, QColor(self.acc))
        g.setColorAt(1.0, qcol(self.acc, 40))
        p.fillRect(QRectF(0, 1, w, 1), QBrush(g))


class Gauge(QWidget):
    """Gauge emas + ticks + GLOBE penuh di dalam ring (permintaan user):
    angka % di dalam ring DIHAPUS (dobel dgn verdict sebelah); icon bola
    dunia wireframe memenuhi bagian dalam ring, warna ikut skor."""

    def __init__(self, dash, size=150):
        super().__init__()
        self.dash = dash
        # v4.49 (user): gauge SCALE-AWARE -- ring, ticks, arc & globe
        # mengikuti parameter size; dulu hard-code 150px -> saat widget
        # dikecilkan gambar terpotong (tampil rusak).  size=150 = persis
        # tampilan asli.
        self.setFixedSize(size, size)
        self._size = size
        u = size / 150.0
        R0 = size / 2.0 - 13.0 * u
        pen0 = max(4.0, 10.0 * u)
        inner = int(2 * R0 - pen0 - 6)      # diameter dalam ring bersih
        self.gglobe = GlobeCyber(self, size=max(36, inner), opacity=1.0,
                                 disk=True)
        self.gglobe.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        g_w = self.gglobe.width()
        self.gglobe.move((size - g_w) // 2, (size - g_w) // 2)
        self.gglobe.raise_()

    def paintEvent(self, _e):
        import math
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        sc, cc = getattr(self.dash, "g_disp", self.dash.g_sc), QColor(self.dash.g_cc)
        u = self._size / 150.0
        cx = cy = self._size / 2.0
        R = self._size / 2.0 - 13.0 * u
        ring = QLinearGradient(0, cy - R, 0, cy + R)
        ring.setColorAt(0.0, QColor("#3a3d58"))
        ring.setColorAt(1.0, QColor("#22243a"))
        pen = QPen(QBrush(ring), max(4, 10 * u))
        pen.setCapStyle(Qt.FlatCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), R, R)
        for a in range(0, 360, 30):
            r1, r2 = R + 4 * u, R + 8 * u
            col = cc if a <= 3.6 * max(sc, 1) - 90 else QColor("#33364e")
            p.setPen(QPen(col, 1))
            p.drawLine(QPointF(cx + r1 * math.cos(math.radians(a)),
                               cy + r1 * math.sin(math.radians(a))),
                       QPointF(cx + r2 * math.cos(math.radians(a)),
                               cy + r2 * math.sin(math.radians(a))))
        if sc > 0:
            g = QLinearGradient(cx - R, cy - R, cx + R, cy + R)
            g.setColorAt(0.0, QColor(GOLD))
            g.setColorAt(1.0, QColor(cc))
            p.setPen(QPen(QBrush(g), max(4, 10 * u)))
            p.drawArc(QRectF(cx - R, cy - R, 2 * R, 2 * R), 90 * 16,
                      int(-3.6 * min(sc, 100)) * 16)
        # v3.87: bola dunia = child widget GlobeCyber BERPUTAR di tengah
        # (digambar sendiri oleh child, di ATAS ring)


class Bars(QWidget):
    def __init__(self, dash):
        super().__init__()
        self.dash = dash
        self.setMinimumHeight(72)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top = getattr(self.dash, "cf_top", None) or {}
        bull = top.get("signal", "-") == "BUY"
        comps = top.get("components") or {}
        w = self.width()
        y0 = 4
        for k, nm in CF_NAMES:
            v = float(comps.get(k, 0) or 0)
            word = word_for(k, "BUY" if bull else "SELL", v)
            if word in ("Bullish", "Uptrend"):
                c0 = QColor(GRN)
            elif word in ("None", "Outside", "Weak"):
                c0 = QColor(DIM2)
            else:
                c0 = QColor(RED)
            p.setPen(QColor("#565b7a")); p.setFont(sans(7))
            p.drawText(2, y0 + 8, "\u2714")
            p.setPen(QColor(DIM))
            p.drawText(16, y0 + 8, nm)
            # v4.49 adaptif: kolom sempit -> word rata-kanan sebelum
            # bar; bar zone mulai 58% (dulu 40%/44% = tumpang tindih)
            wide = w >= 520
            wx = int(w * (0.40 if wide else 0.55)) \
                - p.fontMetrics().horizontalAdvance(word)
            p.setFont(sans(7, True)); p.setPen(c0)
            p.drawText(wx, y0 + 8, word)
            bx0 = int(w * (0.44 if wide else 0.58))
            p.setPen(QPen(QColor("#20222f"), 1))
            p.setBrush(QBrush(QColor("#14141d")))
            p.drawRoundedRect(QRectF(bx0, y0 + 1, w - 34 - bx0, 10), 3, 3)
            if v > 0:
                g = QLinearGradient(bx0, 0, w - 34, 0)
                g.setColorAt(0.0, qcol(c0, 110))
                g.setColorAt(1.0, c0)
                p.setBrush(QBrush(g)); p.setPen(Qt.NoPen)
                p.drawRoundedRect(QRectF(bx0, y0 + 1,
                                         max(3, (w - 34 - bx0) * v / 100.0),
                                         10), 3, 3)
            p.setPen(QColor(DIM)); p.setFont(mono(7))
            t0 = "%.0f%%" % v
            p.drawText(w - 2 - p.fontMetrics().horizontalAdvance(t0),
                       y0 + 8, t0)
            y0 += 11


class MarketBars(QWidget):
    def __init__(self, dash):
        super().__init__()
        self.dash = dash
        self.setFixedHeight(52)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        y0 = 4
        for k in ("SYDNEY", "TOKYO", "LONDON", "NEW YORK"):
            a, z = SESSIONS_HRS[k]
            ln = (z - a) if z >= a else (z + 24 - a)
            cur = (self.dash.hr - a) if self.dash.hr >= a else \
                (self.dash.hr + 24 - a)
            f0 = cur / float(ln) if 0 <= cur < ln else 0.0
            p.setPen(QPen(QColor("#20222f"), 1))
            p.setBrush(QBrush(QColor("#14141d")))
            p.drawRoundedRect(QRectF(0, y0, w, 6), 3, 3)
            if f0 > 0:
                g = QLinearGradient(0, 0, w, 0)
                g.setColorAt(0.0, qcol(GRN, 120))
                g.setColorAt(1.0, QColor(GRN))
                p.setBrush(QBrush(g)); p.setPen(Qt.NoPen)
                p.drawRoundedRect(QRectF(0, y0, max(6, w * f0), 6), 3, 3)
            y0 += 12


class LED(QWidget):
    """LED radial dengan halo glow."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(18, 18)
        self.col = QColor(AMBER)
        self.ph = False

    def set_col(self, col, ph=None):
        self.col = QColor(col)
        if ph is not None:
            self.ph = ph
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        halo = mix(QColor(BG), self.col, 0.38 if self.ph else 0.16)
        g = QRadialGradient(QPointF(9, 9), 9)
        g.setColorAt(0.0, QColor(self.col))
        g.setColorAt(0.45, halo)
        g.setColorAt(1.0, qcol(self.col, 0))
        p.setBrush(QBrush(g))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QRectF(0, 0, 18, 18))
        p.setBrush(QBrush(QColor(self.col)))
        p.drawEllipse(QPointF(9, 9), 3.2, 3.2)


def _hl2(ohlc):
    """Rataan harga (H+L)/2 per candle -- dasar semua indikator (user)."""
    return [(float(k[2]) + float(k[3])) / 2.0 for k in ohlc]


def _ema_series(vals, period):
    """EMA eksponensial (metode EXPONENTIAL, user): seed = SMA period
    pertama; sebelum bar ke period-1 = None (belum valid)."""
    n = len(vals)
    if period < 1 or n < period:
        return [None] * n
    out = [None] * n
    k = 2.0 / (period + 1.0)
    prev = sum(vals[:period]) / float(period)
    out[period - 1] = prev
    for i in range(period, n):
        prev = vals[i] * k + prev * (1.0 - k)
        out[i] = prev
    return out


def _bb_series(vals, period=20, dev=2.1):
    """Bollinger Bands di atas vals (user: periode 20, selisih 2.1,
    stddev populasi spt MT5).  Return (mid, upper, lower); None sebelum
    bar ke period-1."""
    n = len(vals)
    mid = [None] * n
    up = [None] * n
    lo = [None] * n
    if n < period:
        return mid, up, lo
    for i in range(period - 1, n):
        w = vals[i - period + 1:i + 1]
        m = sum(w) / float(period)
        sd = (sum((x - m) ** 2 for x in w) / float(period)) ** 0.5
        mid[i] = m
        up[i] = m + dev * sd
        lo[i] = m - dev * sd
    return mid, up, lo


def _awesome_series(ohlc):
    """Awesome Oscillator standar: SMA 5(HL/2) - SMA 34(HL/2).

    None sampai tersedia 34 candle; dihitung pada seluruh histori sebelum
    pemotongan viewport, sehingga zoom tidak mengubah nilai indikator.
    """
    vals = _hl2(ohlc)
    out = [None] * len(vals)
    for i in range(33, len(vals)):
        fast = math.fsum(vals[i-4:i+1]) / 5.0
        slow = math.fsum(vals[i-33:i+1]) / 34.0
        out[i] = fast - slow
    return out


# ---- warna indikator chart (user v4.50) ----
_EMA21_C = "#ff9f2e"      # EMA21 ORANGE
_EMA8_C = "#128a45"       # EMA8 HIJAU TUA
_BB_L_C = "#565b7a"       # BB upper/lower ABU-ABU TIPIS


def _chart_x_geometry(total, zoom, width):
    """Visibilitas dan grid X bersama chart harga serta histogram AO."""
    vis = max(10, min(total, int(round(total / zoom))))
    actual = min(total, vis)
    step = max(1.0, (width - 56 - 8) / float(actual))
    cw = min(48.0, max(0.8, step * 0.72))
    return vis, step, cw


def _ao_color(value, previous):
    if previous is None or value == previous:
        return DIM
    return GRN if value > previous else RED


def _chart_geometry(ohlc, series, zoom, width, sl=None, tp=None, pan_y=0.0):
    """Viewport: zoom horizontal dan vertikal, terpusat harga terakhir.

    FIT memuat indikator dan SL/TP; zoom boleh memotong objek di luar layar.
    """
    total = len(ohlc)
    vis, step, cw = _chart_x_geometry(total, zoom, width)
    rows = ohlc[-vis:]
    vals = [float(row[3]) for row in ohlc] + [float(row[2]) for row in ohlc]
    for line in series:
        if line:
            vals.extend(v for v in line if v is not None and math.isfinite(v))
    # Level posisi boleh sangat jauh: hanya FIT perlu memuat semua level.
    # Basis zoom tetap range harga + indikator, agar candle bisa membesar.
    core_lo, core_hi = min(vals), max(vals)
    for level in (sl, tp):
        try:
            v = float(level)
            if v > 0 and math.isfinite(v):
                vals.append(v)
        except (TypeError, ValueError):
            pass
    lo, hi = min(vals), max(vals)
    if hi <= lo:
        pad = max(abs(hi) * 0.001, 0.00001)
        lo, hi = lo - pad, hi + pad
    pad = (hi - lo) * 0.07
    lo, hi = lo - pad, hi + pad
    if zoom > 1.0:
        # Berikan pembesaran vertikal nyata bahkan ketika range BB lebar.
        mid = float(rows[-1][4])
        core_span = core_hi - core_lo
        if core_span <= 0:
            core_span = max(abs(mid) * 0.002, 0.00002)
        half = core_span * 1.14 / (2.0 * zoom)
        lo, hi = mid - half, mid + half
        # Pan positif menaikkan rentang harga: gambar mengikuti drag ke bawah.
        shift = (hi - lo) * pan_y
        lo, hi = lo + shift, hi + shift
    return vis, lo, hi, step, cw


def _chart_time_label(ts, tf, source=""):
    fmt0 = "%H:%M" if tf in ("M1", "M5", "M15", "M30") else \
        ("%d/%m %H:%M" if tf in ("H1", "H4") else "%d/%m/%y")
    # MT5 API: UTC. MT4 iTime() adalah waktu server broker, bukan UTC.
    offset = 0 if str(source).upper() == "MT4" else 7 * 3600
    try:
        return time.strftime(fmt0, time.gmtime(int(ts) + offset))
    except (OverflowError, OSError, ValueError, TypeError):
        return "--"


def _chart_source_display(source):
    """Hilangkan label SIMULASI hanya dari teks chart, metadata tetap utuh."""
    return " | ".join(part.strip() for part in str(source or "").split("|")
                      if part.strip() and part.strip().upper() != "SIMULASI")


class Chart(QWidget):
    """Chart kustom mewah: legend OHLC hover, glow, gradient, gold pill."""

    def __init__(self, dash):
        super().__init__()
        self.dash = dash
        self.setMinimumHeight(280)  # Ukuran besar pada layar lega; adaptif bila layar pendek.
        self.setMouseTracking(True)
        self.mx = self.my = -1
        self.top = {}
        self.zoom = 1.0             # v4.52 (user): 1.0 = lihat semua
        self.pan_y = 0.0            # pergeseran relatif terhadap tinggi viewport
        self._drag_y = None
        self.ao_values = []
        self.setToolTip("AO: SMA 5 dan SMA 34 pada HL/2. Scroll: zoom. "
                        "Tahan klik kiri pada grafik harga untuk geser atas/bawah. FIT: reset.")

    def _price_height(self):
        """Ruang harga dan AO berbagi widget chart, tanpa panel baru."""
        total = self.height()
        ao_height = min(86, max(58, int(total * 0.24)))
        return max(1, total - ao_height)

    def _reset_pan(self):
        self.pan_y = 0.0
        self._drag_y = None
        self.unsetCursor()

    def set_top(self, top):
        new = top or {}
        old_symbol = self.top.get("symbol")
        new_symbol = new.get("symbol")
        if old_symbol and new_symbol and old_symbol != new_symbol:
            self._reset_pan()
        self.top = new
        self.ao_values = _awesome_series(self.top.get("ohlc") or [])
        d = self.dash
        d.lb_chsym.setText(self.top.get("symbol", "-"))
        self.update()

    # ---- v4.52 (user): ZOOM IN / ZOOM OUT ----
    def _zoom_step(self, dir0):
        """dir0 +1 = zoom IN (candle membesar), -1 = zoom OUT,
        0 = FIT (lihat semua).  Clamp: minimal 10 candle terlihat."""
        if dir0 == 0:
            self.zoom = 1.0
        else:
            self.zoom = min(12.0, max(1.0, self.zoom *
                                      (1.25 if dir0 > 0 else 1.0 / 1.25)))
        if self.zoom <= 1.0:
            self._reset_pan()
        self.update()

    def wheelEvent(self, e):
        d0 = e.angleDelta().y()
        if d0:
            self._zoom_step(1 if d0 > 0 else -1)

    def mousePressEvent(self, e):
        pos = e.position()
        # Drag hanya pada area candle, bukan sumbu harga/waktu atau saat FIT.
        if (e.button() == Qt.LeftButton and self.zoom > 1.0 and
                len(self.top.get("ohlc") or []) >= 2 and
                0 <= pos.x() < self.width() - 56 and
                8 <= pos.y() < self._price_height() - 18):
            self._drag_y = pos.y()
            self.setCursor(Qt.ClosedHandCursor)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self.mx, self.my = e.position().x(), e.position().y()
        if self._drag_y is not None:
            if e.buttons() & Qt.LeftButton and self.zoom > 1.0:
                delta = self.my - self._drag_y
                self.pan_y = max(-20.0, min(20.0, self.pan_y +
                                            delta / float(max(1, self._price_height() - 26))))
                self._drag_y = self.my
            else:
                self._drag_y = None
                self.unsetCursor()
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._drag_y is not None:
            self._drag_y = None
            self.unsetCursor()
            self.update()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def leaveEvent(self, _e):
        self.mx = self.my = -1
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top = self.top
        ohlc = top.get("ohlc") or []
        W, H = self.width(), self._price_height()
        p.fillRect(self.rect(), QColor("#0a0a11"))
        try:
            last = float(ohlc[-1][4])
            first = float(ohlc[0][4])
            chg = (last - first) / first * 100 if first else 0.0
        except (IndexError, TypeError, ValueError, ZeroDivisionError):
            last, chg = 0.0, 0.0
        digits = top.get("digits", 2)
        dcol = QColor(GRN if chg >= 0 else RED)
        d = self.dash
        d.lb_chpx.setText(fmt(last, digits))
        d.lb_chpx.setStyleSheet("color:%s;font-size:11pt;font-weight:bold;"
                                "background:transparent;" % dcol.name())
        d.lb_chpct.setText(("\u25b2 +" if chg >= 0 else "\u25bc ")
                           + "%.2f%%" % chg)
        d.lb_chpct.setStyleSheet("color:%s;font-size:9pt;font-weight:bold;"
                                 "background:transparent;" % dcol.name())
        if len(ohlc) < 2:
            p.setPen(QColor(DIM)); p.setFont(sans(8))
            msg = top.get("chart_message") or "menunggu data candle..."
            p.drawText(QRectF(0, 0, W, H), Qt.AlignCenter, msg)
            self._paint_awesome(p, H)
            return
        R = 56
        PW = W - R
        # ---- v4.50 (user): INDIKATOR DI CHART, semua di rataan HL/2 --
        # EMA13 hijau (M1-M30), EMA21 orange dan EMA8 hijau tua
        # (semua TF M1-MN), EMA120 merah tebal (semua TF M1-MN), BB semua TF.
        tfv = getattr(self.dash, "tf", "M15") or "M15"
        higher = tfv in ("H1", "H4", "D1", "W1", "MN")
        srcv = _hl2(ohlc)
        ema13 = None if higher else _ema_series(srcv, 13)
        ema21 = _ema_series(srcv, 21)
        ema8 = _ema_series(srcv, 8)
        ema120 = _ema_series(srcv, 120)
        bbm, bbu, bbl = _bb_series(srcv, 20, 2.1)
        # v4.51 (user): BB kedua -- periode 20, SELISIH 3.000, semua TF
        # (middle-nya = garis sama dgn BB 20/2.1 karena period & sumber
        # sama; yang baru terlihat = pita upper/lower lebih LEBAR)
        bbm3, bbu3, bbl3 = _bb_series(srcv, 20, 3.0)
        # Riwayat ekstra dipakai utk warmup, bukan memadatkan chart FIT.
        # Indikator dihitung di atas SELURUH data sebelum slice ini.
        ohlc = ohlc[-260:]
        ema13 = ema13[-260:] if ema13 else ema13
        ema21 = ema21[-260:] if ema21 else ema21
        ema8 = ema8[-260:] if ema8 else ema8
        ema120 = ema120[-260:] if ema120 else ema120
        bbm, bbu, bbl = bbm[-260:], bbu[-260:], bbl[-260:]
        bbm3, bbu3, bbl3 = bbm3[-260:], bbu3[-260:], bbl3[-260:]
        # ---- v4.52 (user): ZOOM -- tampilkan hanya 'vis' candle
        # TERAKHIR.  Indikator tetap dihitung dari SEMUA data di atas
        # (EMA/BB kontinu), hanya jendela tampil yang dislice.
        n_full = len(ohlc)
        vis, lo, hi, step, cw = _chart_geometry(
            ohlc, (ema13, ema21, ema8, ema120, bbm, bbu, bbl, bbu3, bbl3),
            self.zoom, W, top.get("sl"), top.get("tp"), self.pan_y)
        if vis < n_full:
            ohlc = ohlc[-vis:]
        ema13 = ema13[-vis:] if ema13 else ema13
        ema21 = ema21[-vis:] if ema21 else ema21
        ema8 = ema8[-vis:] if ema8 else ema8
        ema120 = ema120[-vis:] if ema120 else ema120
        bbm = bbm[-vis:] if bbm else bbm
        bbu = bbu[-vis:] if bbu else bbu
        bbl = bbl[-vis:] if bbl else bbl
        bbm3 = bbm3[-vis:] if bbm3 else bbm3
        bbu3 = bbu3[-vis:] if bbu3 else bbu3
        bbl3 = bbl3[-vis:] if bbl3 else bbl3
        # label % & harga terakhir ikut jendela yang terlihat
        try:
            last = float(ohlc[-1][4])
            first = float(ohlc[0][4])
            chg = (last - first) / first * 100 if first else 0.0
        except (IndexError, TypeError, ValueError, ZeroDivisionError):
            last, chg = 0.0, 0.0
        dcol = QColor(GRN if chg >= 0 else RED)
        d.lb_chpx.setText(fmt(last, digits))
        d.lb_chpx.setStyleSheet("color:%s;font-size:11pt;font-weight:bold;"
                                "background:transparent;" % dcol.name())
        d.lb_chpct.setText(("\u25b2 +" if chg >= 0 else "\u25bc ")
                           + "%.2f%%" % chg)
        d.lb_chpct.setStyleSheet("color:%s;font-size:9pt;font-weight:bold;"
                                 "background:transparent;" % dcol.name())
        def y(v):
            return 8 + (hi - v) / (hi - lo) * (H - 26)

        for b0 in range(3):
            p.fillRect(0, int(H * b0 / 3.0), W,
                       int(H * (b0 + 1) / 3.0) - int(H * b0 / 3.0),
                       mix("#0a0a11", BG, 0.22 * b0 / 2.0))
        # v4.49 (user): ANIMASI DI CHART DIHAPUS -- latar statis
        pen = QPen(QColor("#191926"), 1)
        pen.setStyle(Qt.CustomDashLine)
        pen.setDashPattern([2, 4])
        p.setBrush(Qt.NoBrush)
        for g0 in range(5):
            gy = 8 + (H - 26) * g0 / 4.0
            p.setPen(pen)
            p.drawLine(QPointF(0, gy), QPointF(PW, gy))
            gv = hi - (hi - lo) * g0 / 4.0
            p.setPen(QColor("#565b7a")); p.setFont(mono(6))
            p.drawText(QPointF(W - R + 6, gy + 3), fmt(gv, digits))
        n = len(ohlc)
        # Candle terpusat dalam slot, membesar bersama zoom.
        x_offset = (step - cw) / 2.0
        cl = [float(k[4]) for k in ohlc]
        p.save()
        p.setClipRect(QRectF(0, 8, PW, H - 26))
        apath = QPainterPath()
        for i0 in range(n):
            pt = QPointF(4 + i0 * step + step / 2, y(cl[i0]))
            if i0 == 0:
                apath.moveTo(pt)
            else:
                apath.lineTo(pt)
        afill = QPainterPath(apath)
        afill.lineTo(4 + (n - 1) * step + step / 2, H - 20)
        afill.lineTo(4 + step / 2, H - 20)
        afill.closeSubpath()
        grad = QLinearGradient(QPointF(0, 8), QPointF(0, H - 20))
        ctop = QColor(dcol); ctop.setAlpha(44)
        cbot = QColor(dcol); cbot.setAlpha(0)
        grad.setColorAt(0.0, ctop)
        grad.setColorAt(1.0, cbot)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(grad))
        p.drawPath(afill)
        for i0, k in enumerate(ohlc):
            x0 = 4 + i0 * step + x_offset
            up = float(k[4]) >= float(k[1])
            c0 = QColor(GRN if up else RED)
            xc = x0 + cw / 2
            p.setPen(QPen(c0, 1))
            p.drawLine(QPointF(xc, y(float(k[2]))), QPointF(xc, y(float(k[3]))))
            ytp, ybt = y(max(float(k[1]), float(k[4]))), \
                y(min(float(k[1]), float(k[4])))
            if ybt - ytp < 1:
                ybt = ytp + 1
            p.setBrush(QBrush(c0))
            p.drawRect(QRectF(x0, ytp, cw, ybt - ytp))
        p.setBrush(Qt.NoBrush)
        # v4.50 (user): garis harga cyan lama DIGANTI 5 indikator agar
        # chart bersih (gradasi area di bawah harga tetap ada).

        def _poly(series, col, w0=1, dashed=False):
            if not series:
                return
            pen0 = QPen(QColor(col), w0)
            if dashed:
                pen0.setStyle(Qt.DashLine)
            p.setPen(pen0)
            p.setBrush(Qt.NoBrush)
            path = QPainterPath()
            active = False
            for i0 in range(n):
                v0 = series[i0]
                if v0 is None:
                    active = False
                    continue
                pt = QPointF(4 + i0 * step + step / 2, y(v0))
                if active:
                    path.lineTo(pt)
                else:
                    path.moveTo(pt)
                    active = True
            p.drawPath(path)

        _poly(bbm, CY, 1, dashed=True)          # BB middle BIRU putus-putus
        _poly(bbu, _BB_L_C, 1)                  # BB upper abu-abu tipis
        _poly(bbl, _BB_L_C, 1)                  # BB lower abu-abu tipis
        _poly(bbm3, CY, 1, dashed=True)         # v4.51 BB(20,3.0) middle
        _poly(bbu3, _BB_L_C, 1)                 #   upper abu tipis (lebar)
        _poly(bbl3, _BB_L_C, 1)                 #   lower abu tipis (lebar)
        if ema13 is not None:
            _poly(ema13, GRN, 1)                # EMA13 HIJAU (M1-M30)
        _poly(ema21, _EMA21_C, 1)               # EMA21 ORANGE (semua TF)
        if ema8 is not None:
            _poly(ema8, _EMA8_C, 1)             # EMA8 HIJAU TUA (semua TF)
        if ema120 is not None:
            _poly(ema120, RED, 3)               # EMA120 MERAH TEBAL (semua TF)
        p.restore()
        for val, c0, nm in ((top.get("sl"), RED, "SL"),
                            (top.get("tp"), GRN, "TP")):
            try:
                v = float(val)
                if v > 0 and lo <= v <= hi:
                    yy = y(v)
                    pen2 = QPen(QColor(c0), 1)
                    pen2.setStyle(Qt.CustomDashLine)
                    pen2.setDashPattern([3, 3])
                    p.setPen(pen2)
                    p.drawLine(QPointF(0, yy), QPointF(PW, yy))
                    p.setPen(QColor(c0)); p.setFont(mono(6, True))
                    p.drawText(QPointF(5, yy - 3), nm)
                    p.setBrush(qcol(c0, 40))
                    p.setPen(QPen(QColor(c0), 1))
                    p.drawRoundedRect(QRectF(PW + 2, yy - 6, R - 4, 12), 6, 6)
                    p.setFont(mono(6))
                    p.drawText(QPointF(PW + 7, yy + 3), fmt(v, digits))
            except (TypeError, ValueError):
                pass
        if lo <= last <= hi:
            ly = y(last)
            pen3 = QPen(dcol, 1)
            pen3.setStyle(Qt.CustomDashLine)
            pen3.setDashPattern([1, 3])
            p.setPen(pen3)
            p.drawLine(QPointF(0, ly), QPointF(PW, ly))
            p.setBrush(QBrush(dcol)); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(2, ly), QPointF(8, ly - 4),
                                     QPointF(8, ly + 4)]))
            gpill = QLinearGradient(PW, 0, W, 0)
            gpill.setColorAt(0.0, dcol)
            gpill.setColorAt(1.0, mix(dcol, GOLD, 0.25))
            p.setBrush(QBrush(gpill))
            p.drawRoundedRect(QRectF(PW + 2, ly - 7, R - 4, 14), 7, 7)
            p.setPen(QColor("#101014")); p.setFont(mono(6, True))
            p.drawText(QPointF(PW + 7, ly + 3), fmt(last, digits))
            if getattr(self.dash, "_aph", False):
                p.setBrush(QBrush(qcol(dcol, 210)))
                p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(4 + (n - 1) * step + step / 2, ly), 2.6, 2.6)
        p.setPen(QColor("#565b7a")); p.setFont(mono(6))
        for i0 in (0, n // 3, n * 2 // 3, n - 1):
            t0 = _chart_time_label(ohlc[i0][0], tfv, top.get("chart_source_kind"))
            x0 = 4 + i0 * step + step / 2
            p.drawText(QPointF(min(max(x0 - 12, 2), PW - 26), H - 7), t0)
        source = _chart_source_display(top.get("chart_source"))
        if source:
            p.setPen(QColor(AMBER if str(top.get("chart_source_kind") or "").upper() == "SIMULASI" else DIM2))
            p.setFont(sans(7))
            p.drawText(QPointF(10, H - 42), source)
        notice = top.get("chart_notice") or ""
        if len(srcv) < 121:
            notice = (notice + "  |  " if notice else "") + \
                "EMA120: riwayat belum cukup (%d candle; perlu 121)" % len(srcv)
        if notice:
            p.setPen(QColor(AMBER)); p.setFont(sans(7))
            p.drawText(QPointF(10, H - 27), notice)
        hi0 = None
        if 0 <= self.mx <= PW and 2 <= self.my <= H - 20:
            penx = QPen(QColor(DIM), 1)
            penx.setStyle(Qt.CustomDashLine)
            penx.setDashPattern([1, 3])
            p.setPen(penx)
            i0 = int(max(0, min(n - 1, (self.mx - 4) / step)))
            xc = 4 + i0 * step + step / 2
            p.drawLine(QPointF(xc, 0), QPointF(xc, H - 20))
            p.drawLine(QPointF(0, self.my), QPointF(PW, self.my))
            vv = hi - (self.my - 8) * (hi - lo) / float(H - 26)
            p.setBrush(QBrush(mix("#0a0a11", ACC, 0.75))); p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(PW + 2, self.my - 6, R - 4, 12), 6, 6)
            p.setPen(QColor("#101014")); p.setFont(mono(6, True))
            p.drawText(QPointF(PW + 7, self.my + 3), fmt(vv, digits))
            hi0 = i0
        if hi0 is not None:
            k = ohlc[hi0]
            t0 = _chart_time_label(k[0], tfv, top.get("chart_source_kind"))
            info = ("%s   O %s   H %s   L %s   C %s" % (
                t0, fmt(k[1], digits), fmt(k[2], digits),
                fmt(k[3], digits), fmt(k[4], digits)))
            up = float(k[4]) >= float(k[1])
            p.setBrush(qcol("#0a0a11", 200))
            p.setPen(QPen(qcol(GOLD2, 120), 1))
            pr = p.fontMetrics().horizontalAdvance(info) + 16
            p.drawRoundedRect(QRectF(6, 6, pr, 16), 4, 4)
            p.setPen(QColor(GRN if up else RED)); p.setFont(mono(7))
            p.drawText(QPointF(14, 17), info)
        self._paint_awesome(p, H)

    def _paint_awesome(self, p, price_height):
        """Gambar histogram di dalam area bawah widget Chart yang sama."""
        p.save()
        try:
            p.translate(0, price_height)
            W,H=self.width(),self.height()-price_height;PW=W-56
            p.setPen(QPen(QColor("#303047"), 1));p.drawLine(QPointF(0,0),QPointF(W,0))
            p.setFont(sans(8,True));p.setPen(QColor(GOLD))
            p.drawText(QPointF(10,15),"AWESOME OSCILLATOR (5, 34)")
            if len(self.ao_values) < 34:
                p.setFont(sans(7));p.setPen(QColor(DIM))
                p.drawText(QPointF(10,38),"Menunggu data: %d / 34 candle" % len(self.ao_values))
                return
            rows=self.top.get("ohlc") or []
            n_full=min(260,len(rows))
            vis,step,cw=_chart_x_geometry(n_full,self.zoom,W)
            start=len(rows)-min(n_full,vis)
            visible=self.ao_values[start:]
            finite=[v for v in visible if v is not None and math.isfinite(v)]
            if not finite:
                p.setFont(sans(7));p.setPen(QColor(DIM))
                p.drawText(QPointF(10,38),"Nilai AO belum tersedia di viewport")
                return
            latest=self.ao_values[-1]
            if latest is not None and math.isfinite(latest):
                p.setFont(mono(7,True));p.setPen(QColor(TX))
                p.drawText(QPointF(215,15),"%+.5f" % latest)
            lo,hi=min(min(finite),0.0),max(max(finite),0.0)
            if hi <= lo:
                lo,hi=-1.0,1.0
            pad=(hi-lo)*0.08;lo-=pad;hi+=pad
            y0,y1=22.0,float(H-7)
            def y(value):return y0+(hi-value)*(y1-y0)/(hi-lo)
            zero=y(0.0)
            p.setPen(QPen(QColor("#51566b"),1));p.drawLine(QPointF(0,zero),QPointF(PW,zero))
            p.setFont(mono(6));p.setPen(QColor(DIM))
            p.drawText(QPointF(PW+5,zero+3),"0")
            offset=(step-cw)/2.0
            p.save();p.setClipRect(QRectF(0,y0,PW,y1-y0))
            for i,value in enumerate(visible):
                if value is None or not math.isfinite(value):
                    continue
                absolute=start+i
                prev=self.ao_values[absolute-1] if absolute>0 else None
                yy=y(value)
                p.setPen(Qt.NoPen);p.setBrush(QColor(_ao_color(value,prev)))
                p.drawRect(QRectF(4+i*step+offset,min(yy,zero),cw,max(1.0,abs(zero-yy))))
            p.restore()
        finally:
            p.restore()


def _power_icon(color):
    """Simbol power vektor tanpa ketergantungan emoji/font platform."""
    pix=QPixmap(16,16);pix.fill(Qt.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.Antialiasing)
    pen=QPen(QColor(color),1.8);pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen);p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(2.5,3.5,11,11),45*16,-270*16)
    p.drawLine(QPointF(8,1.5),QPointF(8,8))
    p.end()
    return QIcon(pix)


def _top_icon(name):
    """Icon vector putih; tidak bergantung font/emoji Windows."""
    pix = QPixmap(18, 18)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ffffff"), 1.5))
    p.setBrush(Qt.NoBrush)
    if name == "session":
        p.drawEllipse(QRectF(2, 2, 14, 14))
        p.drawLine(QPointF(9, 4), QPointF(9, 9))
        p.drawLine(QPointF(9, 9), QPointF(12, 11))
    elif name == "modules":
        for x, y in ((2,2),(10,2),(2,10),(10,10)):
            p.drawRoundedRect(QRectF(x, y, 6, 6), 1, 1)
    elif name == "system":
        p.drawRoundedRect(QRectF(1.5, 2.5, 15, 10), 1, 1)
        p.drawLine(QPointF(9, 12.5), QPointF(9, 15.5))
        p.drawLine(QPointF(5, 16), QPointF(13, 16))
    elif name == "developer":
        p.drawEllipse(QRectF(5.5, 1.5, 6, 6))
        p.drawArc(QRectF(2.5, 8, 12, 9), 0, 180 * 16)
        p.drawRoundedRect(QRectF(8, 10.5, 8, 5.5), 0.5, 0.5)
    elif name == "settings":
        p.drawEllipse(QRectF(4, 4, 10, 10))
        p.drawEllipse(QRectF(7, 7, 4, 4))
        for x1,y1,x2,y2 in ((9,1,9,4),(9,14,9,17),(1,9,4,9),(14,9,17,9),
                             (3,3,5,5),(13,13,15,15),(3,15,5,13),(13,5,15,3)):
            p.drawLine(QPointF(x1,y1), QPointF(x2,y2))
    p.end()
    return QIcon(pix)


class InfoIcon(QWidget):
    """Ikon garis emas vektor; tidak bergantung font, emoji atau jaringan."""
    def __init__(self, kind, size=26):
        super().__init__()
        self.kind = kind
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / 48.0, self.height() / 48.0)
        pen = QPen(QColor(GOLD), 2.1)
        pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen); p.setBrush(Qt.NoBrush)
        k = self.kind
        if k == "developer" or k == "account":
            p.drawEllipse(QRectF(17, 4, 14, 14))
            p.drawArc(QRectF(7, 17, 34, 28), 5 * 16, 170 * 16)
            if k == "developer":
                p.drawRoundedRect(QRectF(12, 29, 24, 13), 2, 2)
                p.drawLine(QPointF(9, 44), QPointF(39, 44))
                p.drawEllipse(QRectF(23, 34, 2, 2))
        elif k == "session":
            p.drawEllipse(QRectF(5, 4, 31, 31))
            p.drawEllipse(QRectF(14, 4, 13, 31))
            p.drawLine(QPointF(6, 15), QPointF(35, 15))
            p.drawLine(QPointF(6, 24), QPointF(35, 24))
            p.setBrush(QColor("#11131c"));p.drawEllipse(QRectF(27, 25, 16, 16));p.setBrush(Qt.NoBrush)
            p.drawLine(QPointF(35, 28), QPointF(35, 33));p.drawLine(QPointF(35, 33), QPointF(39, 35))
        elif k == "clock":
            p.drawEllipse(QRectF(7, 7, 34, 34))
            p.drawLine(QPointF(24, 13), QPointF(24, 24));p.drawLine(QPointF(24, 24), QPointF(32, 29))
        elif k == "phone":
            path = QPainterPath(); path.moveTo(12, 7); path.cubicTo(5, 10, 9, 23, 18, 31)
            path.cubicTo(27, 40, 39, 42, 41, 34); path.lineTo(32, 28); path.lineTo(27, 33)
            path.cubicTo(21, 30, 17, 25, 15, 20); path.lineTo(20, 15); path.closeSubpath(); p.drawPath(path)
        elif k == "location":
            path = QPainterPath(); path.moveTo(24, 44); path.cubicTo(18, 35, 11, 26, 11, 18)
            path.cubicTo(11, 0, 37, 0, 37, 18); path.cubicTo(37, 26, 30, 35, 24, 44); p.drawPath(path)
            p.drawEllipse(QRectF(20, 14, 8, 8))
        elif k == "modules":
            for x,y in ((16,4),(4,23),(28,23)):
                path=QPainterPath();path.moveTo(x+8,y);path.lineTo(x+16,y+5);path.lineTo(x+16,y+15)
                path.lineTo(x+8,y+20);path.lineTo(x,y+15);path.lineTo(x,y+5);path.closeSubpath()
                path.moveTo(x,y+5);path.lineTo(x+8,y+10);path.lineTo(x+16,y+5);path.moveTo(x+8,y+10);path.lineTo(x+8,y+20);p.drawPath(path)
        elif k in ("system", "terminal", "engine"):
            p.drawRoundedRect(QRectF(4, 6, 40, 28), 3, 3)
            p.drawLine(QPointF(24, 34),QPointF(24, 41));p.drawLine(QPointF(14, 42),QPointF(34, 42))
            if k == "engine":
                p.drawLine(QPointF(11,20),QPointF(18,26));p.drawLine(QPointF(18,26),QPointF(11,31));p.drawLine(QPointF(23,29),QPointF(35,29))
        elif k in ("risk", "daily"):
            path=QPainterPath();path.moveTo(24,4);path.lineTo(39,10);path.lineTo(37,24)
            path.cubicTo(35,34,30,39,24,43);path.cubicTo(18,39,13,34,11,24);path.lineTo(9,10);path.closeSubpath();p.drawPath(path)
            if k == "daily": p.drawEllipse(QRectF(20,17,10,10))
        elif k == "calendar":
            p.drawRoundedRect(QRectF(7,9,34,32),2,2);p.drawLine(QPointF(7,18),QPointF(41,18))
            p.drawLine(QPointF(16,5),QPointF(16,13));p.drawLine(QPointF(32,5),QPointF(32,13))
            for x in (16,24,32):
                for y in (25,33): p.drawPoint(QPointF(x,y))
        elif k == "scanner":
            p.drawEllipse(QRectF(7,7,24,24));p.drawLine(QPointF(28,28),QPointF(40,40))
        elif k == "strategy":
            p.drawEllipse(QRectF(9,9,30,30));p.drawEllipse(QRectF(19,19,10,10))
            for x1,y1,x2,y2 in ((24,3,24,9),(24,39,24,45),(3,24,9,24),(39,24,45,24)):
                p.drawLine(QPointF(x1,y1),QPointF(x2,y2))
        elif k == "trade":
            path=QPainterPath();path.moveTo(27,4);path.lineTo(12,26);path.lineTo(23,26);path.lineTo(20,44);path.lineTo(37,20);path.lineTo(26,20);path.closeSubpath();p.drawPath(path)
        elif k == "trailing":
            for x,y in ((10,27),(19,21),(28,15),(37,8)):p.drawLine(QPointF(x,40),QPointF(x,y))
        elif k == "news":
            p.drawEllipse(QRectF(8,37,3,3));p.drawArc(QRectF(7,25,14,14),0,90*16);p.drawArc(QRectF(7,15,24,24),0,90*16);p.drawArc(QRectF(7,5,34,34),0,90*16)
        p.end()


def _popup_text(text, size=9, color=TX, bold=False, center=False):
    label = QLabel(text)
    label.setStyleSheet("color:%s;font-size:%dpt;font-weight:%s;background:transparent;border:0;" %
                        (color, size, "bold" if bold else "normal"))
    if center: label.setAlignment(Qt.AlignCenter)
    return label


def _popup_divider():
    line = QFrame(); line.setFixedHeight(1)
    line.setStyleSheet("background:#9b814b;border:0;")
    return line


def _popup_heading(layout, kind, title, subtitle, centered=True):
    icon = InfoIcon(kind, 64 if centered else 42)
    if centered:
        layout.addWidget(icon, 0, Qt.AlignHCenter)
        layout.addWidget(_popup_text(title, 13, TX, True, True))
        layout.addWidget(_popup_text(subtitle, 9, DIM, False, True))
    else:
        row=QHBoxLayout(); row.setSpacing(10);row.addWidget(icon)
        labels=QVBoxLayout();labels.setSpacing(2)
        labels.addWidget(_popup_text(title, 13, GOLD, True))
        labels.addWidget(_popup_text(subtitle, 9, DIM))
        row.addLayout(labels);row.addStretch(1);layout.addLayout(row)
    layout.addSpacing(5);layout.addWidget(_popup_divider());layout.addSpacing(5)


# --------------------------------------------------------------- jendela ----
class Dash(QWidget):
    def __init__(self, ports=None, shot=None):
        super().__init__()
        self.ports = list(ports or PORTS)
        self.shot = shot
        self.client = EngineClient()
        self.active_port = None
        self.snap = {}
        self.need_auth = False
        self.sel_sym = None
        self._sw_map = {}   # v4.34: symbol -> bool switch
        self._lot_map = {}  # v4.37: symbol -> float lot manual
        self.tab = "ALL"
        self.tf = "M15"                    # v4.49: timeframe aktif chart
        self._tf_key = None
        self._tf_cache = {}
        self.tape_segs = []
        self.eq_hist = []
        self.g_sc = 0
        self.g_disp = 0.0
        self.g_cc = DIM2
        self.aurora_ph = 0.0
        self.cf_top = {}
        self.hr = 0.0
        self.setWindowTitle("RBT FX :: TRADING ALGO SYSTEM")
        self.sig = Sig()
        self.sig.data.connect(self._on_data)
        self.sig.lot.connect(self._set_lot_info)
        self.sig.halt_done.connect(self._halt_done)
        self.sig.lot_draft_done.connect(self._lot_draft_done)
        self.sig.telegram_done.connect(self._telegram_done)
        self.sig.telegram_status.connect(self._telegram_status)
        self._halt_pending = False
        self._lot_draft_pending = False
        self._ui_engine_ok = False
        self._tg_generation = 0
        self._build()
        self.thr = threading.Thread(target=self._poll_loop, daemon=True)
        self.thr.start()

    def _ptitle(self, parent, txt, right=None, rcol=DIM, col=GOLD):
        bar = QWidget()
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 5, 10, 2)
        lay.setSpacing(7)
        lay.addWidget(Kicker(col))
        lb = QLabel(txt)
        f = sans(9, True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.6)
        lb.setFont(f)
        lb.setStyleSheet("color:%s;font-size:9pt;font-weight:bold;"
                         "background:transparent;" % TX)
        lay.addWidget(lb)
        lay.addStretch(1)
        if right:
            lr = QLabel(right)
            lr.setFont(sans(7, True))
            lr.setStyleSheet("color:%s;font-size:7pt;font-weight:bold;"
                             "background:transparent;" % rcol)
            lay.addWidget(lr)
        parent.layout().addWidget(bar)
        return bar

    def _chip(self, title):
        icons = {"PYTHON ENGINE":"engine", "MTS":"terminal", "AKUN":"account",
                 "RISK MANAGER":"risk", "DAILY PROTECTION":"daily", "WEEKEND GUARD":"calendar"}
        f=QFrame(); f.setObjectName("popuprow")
        row=QHBoxLayout(f); row.setContentsMargins(9, 6, 9, 6); row.setSpacing(10)
        row.addWidget(InfoIcon(icons[title], 25))
        texts=QVBoxLayout();texts.setSpacing(1)
        t=_popup_text(title, 8, TX, True); t.setObjectName("chipt")
        val=_popup_text("-", 8, DIM);val.setObjectName("chipv")
        texts.addWidget(t);texts.addWidget(val);row.addLayout(texts,1)
        return f, val

    def _build(self):
        self.resize(1306, 824)
        self.setMinimumSize(1024, 740)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(2)

        # Header kompak: informasi tinggal di popup, tidak ada baris kosong.
        hero = HeroBar()
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(8, 3, 8, 3)
        hero_layout.setSpacing(0)
        hl = QHBoxLayout()
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(3)
        hero_layout.addLayout(hl)
        hl.addWidget(Crown())
        hl.addWidget(GoldText("RBT FX", 14))
        divider=QFrame();divider.setFixedSize(1,26)
        divider.setStyleSheet("background:%s;border:0;" % GOLD2)
        hl.addSpacing(4);hl.addWidget(divider);hl.addSpacing(4)
        self.hero_title = QLabel("TRADING ALGO SYSTEM")
        self.hero_title.setStyleSheet("color:#f4dfa7;font-weight:bold;background:transparent;border:0;")
        hl.addWidget(self.hero_title)
        self.hero_ornament = HeaderOrnament()
        hl.addWidget(self.hero_ornament,1)
        self._header_compact = None
        self._resize_header()

        def button(text, icon):
            b = QPushButton(text)
            b.setObjectName("topmenu")
            b.setIcon(_top_icon(icon))
            b.setIconSize(QSize(16, 16))
            hl.addWidget(b)
            return b

        def popup(btn, widget):
            menu = QMenu(btn)
            menu.setObjectName("headerpopup")
            action = QWidgetAction(menu)
            action.setDefaultWidget(widget)
            menu.addAction(action)
            btn.setMenu(menu)
            return menu

        self.btn_session = button("SESION MARKET", "session")
        self.sess_info = {}
        self.sessw = SessionCompact(self)
        self.sessw.setToolTip("Jam sesi indikatif UTC tetap; tidak memperhitungkan DST atau hari libur broker")
        self.menu_session = popup(self.btn_session, self.sessw)

        self.btn_modules = button("MODULS", "modules")
        module_panel = QWidget()
        module_panel.setFixedWidth(310)
        ml = QVBoxLayout(module_panel)
        ml.setContentsMargins(14, 10, 14, 10);ml.setSpacing(5)
        _popup_heading(ml, "modules", "MODULS", "Status Modul Sistem")
        self.lb_mods = {}
        icons = ("scanner", "strategy", "risk", "trade", "trailing", "news")
        for nm, icon in zip(("SCANNER", "STRATEGY", "RISK MANAGER", "TRADE ENGINE",
                             "TRAILING SYSTEM", "NEWS FILTER"), icons):
            box=QFrame();box.setObjectName("popuprow")
            row=QHBoxLayout(box);row.setContentsMargins(8, 4, 8, 4);row.setSpacing(8)
            row.addWidget(InfoIcon(icon, 23))
            row.addWidget(_popup_text(nm, 8, TX, True), 1)
            value=_popup_text("[--]", 8, DIM, True, True);value.setMinimumWidth(57)
            row.addWidget(value);ml.addWidget(box);self.lb_mods[nm]=value
        ml.addSpacing(4);ml.addWidget(_popup_divider());ml.addSpacing(3)
        self.lb_modules_footer=_popup_text("STATUS MODUL TIDAK DIKETAHUI", 7, DIM, True, True)
        self.lb_modules_footer.setWordWrap(True);ml.addWidget(self.lb_modules_footer)
        self.menu_modules = popup(self.btn_modules, module_panel)

        self.btn_system = button("SISTEM TRADING", "system")
        system_panel = QWidget()
        system_panel.setFixedWidth(370)
        sl = QVBoxLayout(system_panel)
        sl.setContentsMargins(14, 12, 14, 12);sl.setSpacing(5)
        _popup_heading(sl, "system", "SISTEM TRADING", "Informasi status sistem", False)
        self.ch = {}
        for key in ("PYTHON ENGINE", "MTS", "AKUN", "RISK MANAGER",
                    "DAILY PROTECTION", "WEEKEND GUARD"):
            fc, val = self._chip(key);sl.addWidget(fc);self.ch[key] = (fc, val)
        sl.addSpacing(3);sl.addWidget(_popup_divider())
        self.lb_system_footer=_popup_text("STATUS SISTEM TIDAK DIKETAHUI", 7, DIM, False, True)
        sl.addWidget(self.lb_system_footer)
        self.menu_system = popup(self.btn_system, system_panel)

        self.btn_developer = button("DEVELOPER", "developer")
        dev_panel = QWidget()
        dev_panel.setFixedWidth(300)
        dl = QVBoxLayout(dev_panel)
        dl.setContentsMargins(16, 12, 16, 12);dl.setSpacing(7)
        _popup_heading(dl, "developer", "DEVELOPER", "Informasi Pengembang")
        for kind, caption, value in (("account", "NAMA", "RIBUT PRASETYOAJI"),
                                      ("phone", "KONTAK", "0811 347 1112"),
                                      ("location", "LOKASI", "JOMBANG, JAWA TIMUR, IND")):
            box=QFrame();box.setObjectName("popuprow")
            line=QHBoxLayout(box);line.setContentsMargins(9, 8, 9, 8);line.setSpacing(10)
            line.addWidget(InfoIcon(kind, 25),0,Qt.AlignTop)
            text=QVBoxLayout();text.setSpacing(3);text.addWidget(_popup_text(caption, 8, GOLD, True))
            val=_popup_text(value, 9, TX);val.setWordWrap(True);text.addWidget(val)
            line.addLayout(text,1);dl.addWidget(box)
        dl.addSpacing(5);dl.addWidget(_popup_divider());dl.addSpacing(3)
        dl.addWidget(_popup_text("RBT FX · STRATEGY 4", 8, DIM, True, True))
        self.menu_developer = popup(self.btn_developer, dev_panel)

        self.btn_settings = button("PENGATURAN", "settings")
        self.btn_settings.setToolTip("Pengaturan dan status Telegram S4")
        self.btn_settings.clicked.connect(self._open_settings)
        # Belum ada status terverifikasi saat dashboard baru dibuka.
        self.btn_halt = QPushButton("OFFLINE")
        self.btn_halt.setObjectName("haltbtn")
        self.btn_halt.setProperty("hstate", "offline")
        self.btn_halt.setIcon(QIcon())
        self.btn_halt.setIconSize(QSize(14,14))
        self.btn_halt.setEnabled(False)
        self.btn_halt.clicked.connect(self._halt)
        hl.addWidget(self.btn_halt)
        self._upd_armed = 0.0
        self.lb_clock = QLabel("--:--:-- WIB")
        self.lb_clock.setFont(mono(10, True))
        self.lb_clock.setStyleSheet("color:%s;font-size:10pt;font-weight:bold;background:transparent;" % GOLD)
        hl.addWidget(self.lb_clock)
        # Baris jadwal terpisah agar semua menu tetap terbaca di lebar 1024.
        schedule_row = QHBoxLayout(); schedule_row.setSpacing(3)
        schedule_row.addStretch(1)
        def schedule_menu(label, subtitle, kind):
            b = QPushButton(label); b.setObjectName("topmenu")
            b.setIcon(_top_icon("session")); b.setIconSize(QSize(16,16))
            schedule_row.addWidget(b)
            panel=QWidget(); panel.setFixedWidth(345)
            lay=QVBoxLayout(panel);lay.setContentsMargins(14,10,14,10);lay.setSpacing(6)
            _popup_heading(lay, "news" if kind == "news" else "calendar", label, subtitle, False)
            warning=_popup_text("PENYIMPANAN DRAFT • FILTER BELUM AKTIF", 8, AMBER, True)
            warning.setWordWrap(True);lay.addWidget(warning)
            desc=_popup_text("Isi manual dalam WIB. Data belum digunakan untuk order atau penutupan posisi.", 8, TX)
            desc.setWordWrap(True);lay.addWidget(desc)
            edit=QPushButton("ISI / LIHAT JADWAL");edit.setObjectName("topmenu");lay.addWidget(edit)
            menu=popup(b,panel)
            edit.clicked.connect(lambda: (menu.hide(), self._edit_schedule(kind)))
            return b, menu
        self.btn_news,self.menu_news=schedule_menu("SCHEDULE NEWS", "Jadwal seluruh impact", "news")
        self.btn_weekend,self.menu_weekend=schedule_menu("SCHEDULE WEEKEND", "Jadwal per pair", "weekend")
        hero_layout.addLayout(schedule_row)
        self.hero = hero
        self._header_layout = hl
        self._schedule_row = schedule_row
        self._schedule_wide = None
        self._resize_header()
        root.addWidget(hero)

        self.aurora = Aurora(self)
        root.addWidget(self.aurora)

        # ===== TAPE =====
        self.tape = Tape(self)
        root.addWidget(self.tape)

        # ===== CARDS =====
        self.card_defs = [("\u25c8", "BALANCE", AMBER),
                          ("\u25c9", "EQUITY", GOLD),
                          ("\u25b2", "DAILY PROFIT", GRN),
                          ("\u25bc", "DAILY LOSS", AMBER),
                          ("\u2248", "FLOATING TERBUKA", CY),
                          ("\u26a0", "DRAWDOWN", RED),
                          ("\u00a4", "KOMISI / FEE", VIO),
                          ("\u25a3", "OPEN POSITIONS", ACC)]
        crow = QHBoxLayout()
        crow.setSpacing(5)
        self.cards = []
        for ic, ttl, acc in self.card_defs:
            c = Card(ic, ttl, acc, self)
            crow.addWidget(c, 1)
            self.cards.append((c.val, c.sub, c))
        root.addLayout(crow)

        # ===== STATUSBAR =====
        bot = QFrame()
        bot.setObjectName("panel")
        blay = QHBoxLayout(bot)
        blay.setContentsMargins(10, 3, 10, 3)
        self.led = LED()
        blay.addWidget(self.led)
        self.lb_status = QLabel("BOOTING SYSTEM...")
        self.lb_status.setFont(sans(10, True))
        self.lb_status.setStyleSheet("color:%s;font-size:10pt;font-weight:"
                                     "bold;background:transparent;"
                                     % AMBER)
        blay.addWidget(self.lb_status)
        blay.addStretch(1)
        self.ent_pw = QLineEdit()
        self.ent_pw.setEchoMode(QLineEdit.Password)
        self.ent_pw.setPlaceholderText("password")
        self.ent_pw.setFixedWidth(110)
        self.ent_pw.setVisible(False)
        self.ent_pw.returnPressed.connect(self._try_pw)
        self.btn_auth = QPushButton("PASSWORD")
        self.btn_auth.setObjectName("tabbtn")
        self.btn_auth.setVisible(False)
        self.btn_auth.clicked.connect(self._try_pw)
        blay.addWidget(self.ent_pw)
        blay.addWidget(self.btn_auth)
        self.lb_info = QLabel("")
        self.lb_info.setFont(mono(7))
        self.lb_info.setStyleSheet("color:%s;font-size:7pt;background:"
                                   "transparent;" % "#565b7a")
        blay.addWidget(self.lb_info)
        root.addWidget(bot)
        self._ph = False
        pt = QTimer(self)
        pt.timeout.connect(self._pulse)
        pt.start(700)
        at = QTimer(self)
        at.timeout.connect(self._anim_tick)
        at.start(100)

        # ===== AREA UTAMA =====
        mid = QHBoxLayout()
        mid.setSpacing(7)
        root.addLayout(mid, 1)
        left = QVBoxLayout()
        left.setSpacing(5)
        mid.addLayout(left, 1)
        right = QVBoxLayout()
        right.setSpacing(5)
        rw = QWidget()
        rw.setFixedWidth(342)
        rw.setLayout(right)
        mid.addWidget(rw)

        # ---- 1. CHART (BESAR, di atas) ----
        p = Panel()
        pl = QVBoxLayout(p)
        pl.setContentsMargins(2, 0, 2, 2)
        pl.setSpacing(1)
        bar = QWidget()
        bl2 = QHBoxLayout(bar)
        bl2.setContentsMargins(10, 3, 10, 3)
        bl2.setSpacing(7)
        self.lb_chsym = QLabel("-")
        self.lb_chsym.setFont(mono(10, True))
        self.lb_chsym.setStyleSheet("color:%s;font-size:10pt;font-weight:"
                                    "bold;background:transparent;" % TX)
        bl2.addWidget(self.lb_chsym)
        # v4.49 (user): TOOLBAR TIMEFRAME M1 s.d. 1 BULAN (MN) -- bisa
        # diklik utk ngecek; candle ASLI dari engine /api/chart (MT5)
        self.lb_chtf = QLabel(" M15 ")
        self.lb_chtf.setFont(mono(7, True))
        self.lb_chtf.setStyleSheet("color:%s;background:%s;border-radius:5px;"
                                   "padding:1px 5px;" % (GOLD, "#1a1a28"))
        bl2.addWidget(self.lb_chtf)
        self._tf_btns = {}
        for tfn in ("M1", "M5", "M15", "M30", "H1", "H4",
                    "D1", "W1", "MN"):
            btf = QPushButton(tfn)
            btf.setObjectName("tabbtn")
            btf.setCheckable(True)
            btf.setChecked(tfn == "M15")
            btf.setCursor(Qt.PointingHandCursor)
            btf.clicked.connect(lambda _c=False, t0=tfn: self._set_tf(t0))
            self._tf_btns[tfn] = btf
            bl2.addWidget(btf)
        # v4.52 (user): ZOOM IN / ZOOM OUT / FIT di header chart
        for lab, dz in (("+", 1), ("-", -1), ("FIT", 0)):
            bz = QPushButton(lab)
            bz.setObjectName("tabbtn")
            bz.setCursor(Qt.PointingHandCursor)
            bz.setToolTip("Scroll / + / -: zoom. Tahan klik kiri pada chart untuk geser atas/bawah; FIT reset.")
            bz.clicked.connect(
                lambda _c=False, z0=dz: self.chart._zoom_step(z0))
            bl2.addWidget(bz)
        bl2.addStretch(1)
        self.lb_chpct = QLabel("")
        self.lb_chpct.setFont(mono(9, True))
        self.lb_chpct.setStyleSheet("font-size:9pt;font-weight:bold;"
                                    "background:transparent;")
        bl2.addWidget(self.lb_chpct)
        self.lb_chpx = QLabel("-")
        self.lb_chpx.setFont(mono(11, True))
        self.lb_chpx.setStyleSheet("font-size:11pt;font-weight:bold;"
                                   "background:transparent;")
        bl2.addWidget(self.lb_chpx)
        pl.addWidget(bar)
        self.chart = Chart(self)
        pl.addWidget(self.chart, 1)
        left.addWidget(p, 1)

        # ---- 2. SCANNER ----
        p = Panel()
        pl = QVBoxLayout(p)
        pl.setContentsMargins(2, 0, 2, 6)
        pl.setSpacing(3)
        self._ptitle(pl, "MULTI-PAIR SCANNER", "\u25b2 AUTO SCAN \u2699",
                     ACC)
        tabs = QHBoxLayout()
        tabs.setContentsMargins(10, 0, 10, 0)
        tabs.setSpacing(5)
        tbl = QHBoxLayout()
        tbl.setContentsMargins(10, 0, 0, 0)
        tbl.setSpacing(5)
        self.tab_btns = {}
        for name in ("ALL", "FOREX", "GOLD/SILVER", "CRYPTO", "INDEX",
                     "COMMODITY"):
            b = QPushButton(name)
            b.setObjectName("tabbtn")
            b.setCheckable(True)
            b.setChecked(name == "ALL")
            b.clicked.connect(lambda _c=False, n=name: self._set_tab(n))
            tbl.addWidget(b)
            self.tab_btns[name] = b
        tbl.addStretch(1)
        tabs.addLayout(tbl)
        tabs.addStretch(1)
        pl.addLayout(tabs)
        # v3.57: kolom pengisi (stretch) di akhir -> STATUS nempel TREND
        cols = [("#", 26), ("SYMBOL", 86), ("PRICE", 90), ("SPREAD", 56),
                ("REGIME", 86), ("SIGNAL", 60), ("SCORE", 52), ("TREND", 50),
                ("STATUS", 90), ("SW", 40), ("LOT", 56), ("", 24)]
        self.tv = QTableWidget(0, len(cols))
        self.tv.setHorizontalHeaderLabels([c for c, _ in cols])
        self.tv.verticalHeader().setVisible(False)
        self.tv.setShowGrid(False)
        self.tv.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tv.setSelectionBehavior(QTableWidget.SelectRows)
        self.tv.setFocusPolicy(Qt.NoFocus)
        self.tv.setAlternatingRowColors(True)
        self.tv.verticalHeader().setDefaultSectionSize(20)
        self.tv.setFixedHeight(4 * 20 + 28)
        hh = self.tv.horizontalHeader()
        hh.setDefaultSectionSize(60)
        for i0, (_c, w) in enumerate(cols):
            self.tv.setColumnWidth(i0, w)
        hh.setSectionsClickable(False)
        hh.setStretchLastSection(True)
        self.tv.cellClicked.connect(self._on_select)
        # GLOBE CYBER (layout final USER v2): bola dunia berputar di
        # AREA BARIS KOSONG tabel -- DI BAWAH garis header, sebelah kanan
        # kolom STATUS (overlay kolom pengisi kosong; data tak tertutup).
        # v3.57 layout final v3 (user): globe BACKGROUND -- besar & agak
        # cakram solid DI DEPAN tabel: globe UTUH, terang penuh (tanpa
        # transparan), garis tabel tidak memotong.  Tabel ditinggikan ke
        # 4 baris supaya cakram 72px muat utuh di badan tabel.
        # v3.87 (user): globe berputar DIPINDAH ke dalam ring gauge
        # (dulu overlay tabel) -- lihat class Gauge.__init__
        pl.addWidget(self.tv)
        # v4.38 (user): panel LOT MANUAL -- selalu terlihat, isi lot
        # TANPA bergantung tombol di tabel (pilih pair -> tulis lot ->
        # ISI LOT).  Feedback sukses/gagal langsung di sebelahnya.
        lotrow = QHBoxLayout()
        lotrow.setSpacing(5)
        lb_lm = QLabel("LOT MANUAL:")
        lb_lm.setFont(sans(7, True))
        lb_lm.setStyleSheet("color:%s;font-size:7pt;font-weight:bold;"
                            "background:transparent;" % GOLD)
        lotrow.addWidget(lb_lm)
        self.cmb_syms = QComboBox()
        self.cmb_syms.setMinimumWidth(110)
        self.cmb_syms.setStyleSheet(
            "QComboBox{background:#0a0f1e;color:#e8c574;border:1px solid "
            "#243057;border-radius:4px;padding:2px 6px;font-size:8pt;}"
            "QComboBox QAbstractItemView{background:#0a0f1e;"
            "color:#e8c574;}")
        lotrow.addWidget(self.cmb_syms)
        self.ent_lot = QLineEdit()
        self.ent_lot.setPlaceholderText("lot draft, contoh 0.01")
        self.ent_lot.setEnabled(False)
        self.ent_lot.setFixedWidth(110)
        self.ent_lot.setStyleSheet(
            "QLineEdit{background:#0a0f1e;color:#ffd270;border:1px solid "
            "#f0b429;border-radius:4px;padding:2px 6px;font-size:8pt;}")
        self.ent_lot.returnPressed.connect(self._apply_lot)
        lotrow.addWidget(self.ent_lot)
        btn_lot = QPushButton("ISI LOT LALU ENTER")
        self.btn_lot = btn_lot
        btn_lot.setObjectName("tabbtn")
        btn_lot.setEnabled(False)
        btn_lot.setCursor(Qt.PointingHandCursor)
        btn_lot.clicked.connect(self._apply_lot)
        lotrow.addWidget(btn_lot)
        btn_alloff = QPushButton("SEMUA OFF")
        btn_alloff.setObjectName("tabbtn")
        btn_alloff.setCursor(Qt.PointingHandCursor)
        btn_alloff.clicked.connect(self._all_off)
        lotrow.addWidget(btn_alloff)
        self.lb_lot_info = QLabel("")
        self.lb_lot_info.setFont(mono(7))
        lotrow.addWidget(self.lb_lot_info)
        lotrow.addStretch(1)
        pl.addLayout(lotrow)
        left.addWidget(p)


        # ---- 4. POSITIONS ----
        p = Panel()
        pl = QVBoxLayout(p)
        pl.setContentsMargins(2, 0, 2, 6)
        pl.setSpacing(2)
        self.lb_post = self._ptitle(pl, "ACTIVE POSITIONS (0)", None)
        pcols = [("#", 26), ("SYMBOL", 84), ("TYPE", 46), ("LOT", 44),
                 ("ENTRY", 72), ("SL", 64), ("TP", 64), ("", 22),
                 ("PRICE", 70), ("P/L", 62), ("R", 40), ("STATUS", 62)]
        self.tvp = QTableWidget(0, len(pcols))
        self.tvp.setHorizontalHeaderLabels([c for c, _ in pcols])
        self.tvp.verticalHeader().setVisible(False)
        self.tvp.setShowGrid(False)
        self.tvp.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tvp.setSelectionMode(QTableWidget.NoSelection)
        self.tvp.setFocusPolicy(Qt.NoFocus)
        self.tvp.setAlternatingRowColors(True)
        self.tvp.verticalHeader().setDefaultSectionSize(20)
        self.tvp.setFixedHeight(2 * 20 + 28)
        hh = self.tvp.horizontalHeader()
        hh.setDefaultSectionSize(60)
        for i0, (_c, w) in enumerate(pcols):
            self.tvp.setColumnWidth(i0, w)
        hh.setStretchLastSection(True)
        pl.addWidget(self.tvp)
        left.addWidget(p)


        # ===== KOLOM KANAN =====
        # ---- 3. CONFLUENCE (kolom kanan, kompak) ----
        p = Panel()
        pl = QVBoxLayout(p)
        pl.setContentsMargins(2, 0, 2, 5)
        pl.setSpacing(2)
        bar = self._ptitle(pl, "STRATEGY CONFLUENCE", None)
        self.lb_age = QLabel("")
        self.lb_age.setStyleSheet("color:#8a8fa8;font-size:8pt;font-weight:bold;padding:0 6px;")
        bar.layout().addWidget(self.lb_age)
        # v4.49 (user): simbol di baris sendiri -- kolom kanan sempit,
        # jangan gepeng; verdict + skor rapi, valid di baris bawah
        self.lb_cfsym = QLabel("( - )")
        self.lb_cfsym.setFont(mono(9, True))
        self.lb_cfsym.setStyleSheet("color:%s;font-size:9pt;font-weight:bold;"
                                    "background:transparent;" % GOLD)
        self.lb_cfsym.setContentsMargins(8, 0, 0, 0)
        pl.addWidget(self.lb_cfsym)
        crow2 = QHBoxLayout()
        crow2.setContentsMargins(8, 0, 8, 0)
        crow2.setSpacing(10)
        self.gauge = Gauge(self, size=84)   # kompak + UTUH (scale-aware)
        crow2.addWidget(self.gauge, 0, Qt.AlignVCenter)
        cinfo = QVBoxLayout()
        cinfo.setSpacing(2)
        vrow = QHBoxLayout()
        vrow.setSpacing(10)
        self.lb_verdict = QLabel("WAIT")
        self.lb_verdict.setFont(mono(12, True))
        self.lb_verdict.setStyleSheet(
            "color:%s;background:%s;border:1px solid %s;border-radius:6px;"
            "padding:2px 12px;" % (AMBER, PAN2, DIM2))
        vrow.addWidget(self.lb_verdict)
        self.lb_score = QLabel("0%")
        self.lb_score.setFont(mono(12, True))
        self.lb_score.setStyleSheet("color:%s;font-size:12pt;font-weight:"
                                    "bold;background:transparent;"
                                    % DIM2)
        vrow.addWidget(self.lb_score)
        vrow.addStretch(1)
        cinfo.addLayout(vrow)
        self.lb_valid = QLabel("[ STAND BY ]")
        self.lb_valid.setFont(sans(9, True))
        self.lb_valid.setStyleSheet("color:%s;font-size:9pt;font-weight:bold;"
                                    "background:transparent;" % DIM)
        cinfo.addWidget(self.lb_valid)
        self.bars = Bars(self)
        crow2.addLayout(cinfo, 1)
        pl.addLayout(crow2)
        pl.addWidget(self.bars)   # v4.49: baris penuh lebar (lebih lega)
        # v3.91: baris ">> sniper: ..." DIHAPUS dari tampilan
        # (mengganggu pandangan chart, permintaan user).  Alasan blokir
        # tetap bisa dilihat di panel status & API.
        self.lb_why = QLabel("")
        self.lb_why.hide()
        right.addWidget(p)

        # EXECUTION LOG
        p = Panel()
        pl = QVBoxLayout(p)
        pl.setContentsMargins(2, 0, 2, 6)
        pl.setSpacing(2)
        self.log_panel = p
        p.rain = True
        tbar = self._ptitle(pl, "EXECUTION LOG", None)
        self.lb_rec = QLabel("[ REC   ]")
        self.lb_rec.setFont(mono(7, True))
        self.lb_rec.setStyleSheet("color:%s;font-size:7pt;font-weight:bold;"
                                  "background:transparent;" % "#4a4f6a")
        tbar.layout().addWidget(self.lb_rec)
        self.txt = QTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setStyleSheet("background:transparent;border:none;")
        pl.addWidget(self.txt, 1)
        right.addWidget(p, 1)

        # Session dan modul ditampilkan di menu header, bukan panel kanan.
        # Execution log di atas memakai sisa tinggi kolom kanan.

        self.scan = Scanlines(self)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "scan", None):
            self.scan.setGeometry(self.rect())
        if getattr(self, "chart", None):
            minimum = 200 if self.height() < 800 else 280
            if self.chart.minimumHeight() != minimum:
                self.chart.setMinimumHeight(minimum)
        self._resize_header()

    def _resize_header(self):
        """Ukuran judul adaptif; ornamen mengalah lebih dulu daripada menu."""
        if not getattr(self, "hero_title", None):
            return
        # Layar lebar: jadwal sejajar menu lain. Layar sempit: baris kedua,
        # supaya teks tetap utuh dan semua tombol tetap terlihat.
        if getattr(self, "btn_news", None) is not None:
            wide = self.width() >= 1480
            if wide != self._schedule_wide:
                self._schedule_wide = wide
                for btn in (self.btn_news, self.btn_weekend):
                    self._header_layout.removeWidget(btn)
                    self._schedule_row.removeWidget(btn)
                if wide:
                    for btn in (self.btn_news, self.btn_weekend):
                        self._header_layout.insertWidget(self._header_layout.indexOf(self.btn_system), btn)
                else:
                    self._schedule_row.addWidget(self.btn_news)
                    self._schedule_row.addWidget(self.btn_weekend)
                self.hero.setFixedHeight(50 if wide else 78)
        tier = 0 if self.width() < 1060 else (1 if self.width() < 1200 else 2)
        if tier == getattr(self, "_header_compact", None):
            return
        self._header_compact = tier
        font = sans((7, 8, 10)[tier], True)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 0.4 if tier == 2 else 0.0)
        self.hero_title.setFont(font)
        # Tetap ikut layout agar sisa ruang tidak memperlebar tombol menu.
        self.hero_ornament.setVisible(True)

    # ---- interaksi ----
    def _set_tab(self, n):
        self.tab = n
        for nm, b in self.tab_btns.items():
            b.setChecked(nm == n)
        if self.snap:
            self._apply(self.snap)


    def eventFilter(self, obj, ev):
        return super().eventFilter(obj, ev)

    def _on_select(self, row, _col):
        if _col == 9:   # v4.36: klik area kolom SW -> toggle
            it1 = self.tv.item(row, 1)
            if it1 is None:
                return
            sym = it1.text()
            self._toggle_sw(sym, not self._sw_map.get(sym, False))
            return
        it = self.tv.item(row, 1)
        if it:
            self.sel_sym = it.text()
            self._sync_lot_panel(it.text())   # v4.39: panel ikut pair
            if self.snap:
                self._apply(self.snap)

    def _toggle_sw(self, sym, on, btn=None):
        """v4.36: toggle switch pair -- feedback instan (border hijau/
        merah), lalu kirim ke engine (snapshot berikut menyegarkan)."""
        self._sw_map[sym] = bool(on)
        self.sel_sym = sym
        self._sync_lot_panel(sym)   # v4.39: panel ikut pair yang diklik
        if btn is not None:
            try:
                btn.setText("ON" if on else "OFF")
                btn.setStyleSheet(_SW_ON if on else _SW_OFF)
            except Exception:
                pass
        threading.Thread(target=self._sw_bg, args=(sym, bool(on)),
                         daemon=True).start()

    def _sync_lot_panel(self, sym):
        """v4.39 (user): klik pair di tabel -> panel LOT MANUAL otomatis
        pindah ke pair itu (tak perlu cari di dropdown lagi); isian lot
        terisi nilai pair tersebut (kosong = AUTO)."""
        sym = str(sym or "").upper()
        try:
            idx = self.cmb_syms.findText(sym)
            if idx >= 0:
                self.cmb_syms.setCurrentIndex(idx)
        except Exception:
            pass
        try:
            lot = float(self._lot_map.get(sym, 0) or 0)
            self.ent_lot.setText(("%g" % lot) if lot > 0 else "")
        except Exception:
            pass

    def _set_lot_info(self, txt, col):
        """v4.38: feedback panel LOT (thread-safe via sig.lot)."""
        try:
            self.lb_lot_info.setText(str(txt))
            self.lb_lot_info.setStyleSheet(
                "color:%s;font-size:7pt;font-weight:bold;"
                "background:transparent;" % col)
        except Exception:
            pass

    def _apply_lot_panel(self, s):
        syms = []
        for r0 in (s.get("scanner") or []):
            s0 = str(r0.get("symbol") or "")
            if s0 and s0 not in syms:
                syms.append(s0)
        cur = self.cmb_syms.currentText()
        self.cmb_syms.blockSignals(True)
        self.cmb_syms.clear()
        self.cmb_syms.addItems(syms)
        if cur in syms:
            self.cmb_syms.setCurrentText(cur)
        self.cmb_syms.blockSignals(False)
        editable=(self._ui_engine_ok and 'lot_draft_error' in s and not s['lot_draft_error'])
        self.ent_lot.setEnabled(editable)
        self.btn_lot.setEnabled(editable and not self._lot_draft_pending)
        self.ent_lot.setToolTip("Lot draft: belum divalidasi broker dan entry belum aktif. Kosong = hapus draft.")

    def _apply_lot(self):
        if self._lot_draft_pending or not self._ui_engine_ok or not self.active_port:
            self._set_lot_info("ENGINE BELUM SIAP UNTUK DRAFT LOT", AMBER);return
        if 'lot_draft_error' not in self.snap or self.snap['lot_draft_error']:
            self._set_lot_info("FILE DRAFT LOT TIDAK TERSEDIA", RED);return
        sym=self.cmb_syms.currentText().strip();lot=self.ent_lot.text().strip()
        if not sym:
            self._set_lot_info("PILIH PAIR TERLEBIH DAHULU", AMBER);return
        self._lot_draft_pending=True;self.btn_lot.setEnabled(False)
        self._set_lot_info("MENYIMPAN DRAFT LOT...", AMBER)
        threading.Thread(target=self._lot_draft_bg,args=(self.active_port,sym,lot),daemon=True).start()

    def _lot_draft_bg(self,port,sym,lot):
        try:
            body,code=self.client._get(port,'/api/s4_lot_draft')
            state=json.loads(body)
            if code!=200 or state.get('error') or not isinstance(state.get('revision'),int):
                raise ValueError('Draft lot tidak tersedia')
            body,code=self.client._post(port,'/api/s4_lot_draft',
                {'symbol':sym,'lot':lot,'revision':state['revision']})
            result=json.loads(body) if body else {}
            if code!=200:raise ValueError(result.get('error','Gagal menyimpan draft'))
            self.sig.lot_draft_done.emit({'ok':True,'symbol':sym,'lot':result['lots'].get(sym)})
        except (ValueError,TypeError,KeyError,AttributeError):
            self.sig.lot_draft_done.emit({'ok':False,'message':'Gagal menyimpan; cek format, koneksi, atau konflik revisi.'})

    def _lot_draft_done(self,result):
        self._lot_draft_pending=False
        self.btn_lot.setEnabled(self._ui_engine_ok and not self.snap.get('lot_draft_error',True))
        if result.get('ok'):
            value=result.get('lot')
            self._lot_map[result['symbol']]=float(value) if value else 0.0
            self._set_lot_info("DRAFT TERSIMPAN — BELUM VALID BROKER / ENTRY OFF", AMBER)
        else:self._set_lot_info(result.get('message','Gagal menyimpan draft'),RED)

    def _all_off(self):
        """v4.42 (user): matikan SEMUA switch -- perbaiki state tersimpan
        yang tak diinginkan (mis. pair nyala sendiri saat testing)."""
        threading.Thread(target=self._all_off_bg, daemon=True).start()

    def _all_off_bg(self):
        for p in self._post_ports():
            try:
                body, code = self.client.pairs_reset(p)
                if code == 200:
                    self.sig.lot.emit("SEMUA SWITCH DIMATIKAN", GRN)
                    return
            except Exception:
                pass
        self.sig.lot.emit("GAGAL reset -- engine tidak merespons", RED)

    def _post_ports(self):
        """Perintah hanya ke engine S4 yang telah diidentifikasi."""
        return [self.active_port] if self.active_port and self._ui_engine_ok else []

    def _sw_bg(self, sym, on):
        for p in self._post_ports():
            try:
                body, code = self.client.pair_switch(p, sym, on)
                if code == 200:
                    self.sig.lot.emit(
                        "SWITCH %s = %s TERSIMPAN" % (sym, "ON" if on
                                                      else "OFF"), GRN)
                    return
            except Exception:
                pass
        self.sig.lot.emit("GAGAL %s -- engine tidak merespons" % sym, RED)

    def _edit_lot(self, sym, cur, btn=None):
        self.sel_sym=sym;self.cmb_syms.setCurrentText(sym)
        self.ent_lot.setText(("%g" % cur) if cur>0 else "")
        self.ent_lot.setFocus();self.ent_lot.selectAll()
        self._set_lot_info("ISI LOT DRAFT — ENTRY TETAP OFF", AMBER)

    def _edit_schedule(self, kind):
        """Editor penyimpanan draft saja. Tidak dipakai engine trading."""
        ports=self._post_ports()
        if not ports:
            QMessageBox.warning(self, "JADWAL", "Engine S4 belum terverifikasi. Jadwal tidak dapat dimuat atau disimpan.")
            return
        port=ports[0]; body,code=self.client._get(port,"/api/s4_schedule")
        try:
            snapshot=json.loads(body)
            if code!=200 or snapshot.get("error") or not isinstance(snapshot.get("revision"),int): raise ValueError()
            data=snapshot["data"]; revision=snapshot["revision"]
        except (ValueError,TypeError,KeyError):
            QMessageBox.warning(self,"JADWAL","Jadwal tidak tersedia atau file rusak; tidak dapat ditimpa.")
            return
        dlg=QDialog(self);dlg.setWindowTitle("SCHEDULE " + kind.upper() + " — DRAFT")
        dlg.resize(650,500)
        dlg.setStyleSheet("QDialog{background:#10101a;color:#f0f1fa;} QLabel{color:#f0f1fa;} QLineEdit,QTextEdit{background:#090b13;color:#f0f1fa;border:1px solid #3a3851;padding:5px;} QPushButton{background:#252018;color:#e8c574;border:1px solid #b9954a;padding:6px;}")
        v=QVBoxLayout(dlg)
        note=QLabel("DRAFT: hanya penyimpanan. Jadwal BELUM mengendalikan entry atau penutupan posisi.")
        note.setWordWrap(True);note.setStyleSheet("color:#ffc857;font-weight:bold;");v.addWidget(note)
        text=QTextEdit();text.setAcceptRichText(False)
        if kind=="news":
            v.addWidget(QLabel("Periode kalender lengkap (tanggal WIB, YYYY-MM-DD)"))
            dates=QHBoxLayout();start=QLineEdit(data['news']['start']);end=QLineEdit(data['news']['end'])
            start.setPlaceholderText("Dari: YYYY-MM-DD");end.setPlaceholderText("Sampai: YYYY-MM-DD")
            dates.addWidget(start);dates.addWidget(end);v.addLayout(dates)
            info=QLabel("""Satu news per baris: tanggal | jam WIB | mata uang | nama
Contoh: 2026-10-01 | 19:30 | USD | Data ekonomi
Kosong berarti tidak ada news yang Anda masukkan, bukan bukti kalender lengkap.""")
            text.setPlainText("\n".join("%s | %s | %s | %s"%(x['date'],x['time'],x['currency'],x['title']) for x in data['news']['events']))
        else:
            info=QLabel("""Satu pair per baris: PAIR | HARI TUTUP | JAM | HARI BUKA | JAM
Contoh: XAUUSD | JUMAT | 22:00 | SENIN | 05:00
Pair 24/7: BTCUSD | 24/7. Hari dalam WIB, gunakan nama pair broker.""")
            days=('SENIN','SELASA','RABU','KAMIS','JUMAT','SABTU','MINGGU')
            text.setPlainText("\n".join(x['symbol']+' | 24/7' if x['always_open'] else '%s | %s | %s | %s | %s'%(x['symbol'],days[x['close_day']],x['close_time'],days[x['open_day']],x['open_time']) for x in data['weekend']))
        info.setWordWrap(True);v.addWidget(info);v.addWidget(text,1)
        if kind=="news":
            confirm=QCheckBox("Saya sudah memasukkan seluruh news pada rentang tanggal di atas")
            confirm.setObjectName("news_coverage_confirm")
            confirm.setStyleSheet("color:#e8c574;background:transparent;")
            confirm.setChecked(snapshot.get('news_confirmed') is True)
            confirm.setToolTip("Konfirmasi manual hanya untuk persiapan. Filter trading belum aktif.")
            v.addWidget(confirm)
            # Perubahan jadwal memerlukan konfirmasi ulang secara eksplisit.
            start.textChanged.connect(lambda *_:confirm.setChecked(False))
            end.textChanged.connect(lambda *_:confirm.setChecked(False))
            text.textChanged.connect(lambda:confirm.setChecked(False))
        status=QLabel("");status.setWordWrap(True);v.addWidget(status)
        save=QPushButton("SIMPAN DRAFT");v.addWidget(save)
        def do_save():
            try:
                lines=[x.strip() for x in text.toPlainText().splitlines() if x.strip()]
                if kind=="news":
                    events=[]
                    for line in lines:
                        fields=[x.strip() for x in line.split('|')]
                        if len(fields)!=4: raise ValueError("Format news harus 4 kolom dipisah |")
                        events.append(dict(zip(('date','time','currency','title'),fields)))
                    data['news']={'start':start.text().strip(),'end':end.text().strip(),'events':events}
                else:
                    rows=[]
                    for line in lines:
                        fields=[x.strip() for x in line.split('|')]
                        if len(fields)==2 and fields[1].upper()=='24/7':
                            rows.append({'symbol':fields[0],'always_open':True,'close_day':0,'close_time':'00:00','open_day':0,'open_time':'00:00'})
                        elif len(fields)==5:
                            rows.append({'symbol':fields[0],'always_open':False,'close_day':days.index(fields[1].upper()),'close_time':fields[2],'open_day':days.index(fields[3].upper()),'open_time':fields[4]})
                        else: raise ValueError("Format weekend harus 5 kolom atau PAIR | 24/7")
                    data['weekend']=rows
                payload={'revision':revision,'data':data}
                if kind=='news':payload['news_confirmed']=confirm.isChecked()
                response,status_code=self.client._post(port,'/api/s4_schedule',payload)
                if status_code!=200:
                    try: msg=json.loads(response).get('error','Gagal menyimpan')
                    except (ValueError,AttributeError): msg='Gagal menyimpan atau koneksi terputus'
                    raise ValueError(msg)
                dlg.accept()
            except (ValueError,TypeError,KeyError) as e:
                status.setText("GAGAL: " + str(e))
        save.clicked.connect(do_save);dlg.exec()

    def _open_settings(self):
        self._tg_generation += 1
        generation = self._tg_generation
        self._tg_fetch_seq = 0
        dlg = QDialog(self)
        dlg.setWindowTitle("PENGATURAN TELEGRAM — S4")
        dlg.resize(560, 570)
        dlg.setMinimumWidth(460)
        dlg.setStyleSheet("QDialog{background:#10101a;color:#f0f1fa;} QLabel{color:#f0f1fa;} QLineEdit{background:#090b13;color:#f0f1fa;border:1px solid #3a3851;border-radius:5px;padding:7px;} QPushButton{background:#252018;color:#e8c574;border:1px solid #b9954a;border-radius:5px;padding:7px;font-weight:bold;} QPushButton:disabled{color:#777;border-color:#555;}")
        v=QVBoxLayout(dlg);v.setContentsMargins(18,16,18,16)
        title=QLabel("PENGATURAN TELEGRAM");title.setStyleSheet("color:#e8c574;font-size:12pt;font-weight:bold;");v.addWidget(title)
        v.addWidget(QLabel("DAFTAR SAMBUNGAN BOT"))
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setMinimumHeight(130);scroll.setMaximumHeight(220)
        scroll.setStyleSheet("QScrollArea{background:#151720;border:1px solid #625132;border-radius:5px;}")
        container=QWidget();container.setStyleSheet("background:#151720;")
        self._tg_list=QVBoxLayout(container);self._tg_list.setContentsMargins(6,6,6,6)
        self._tg_list.addWidget(QLabel("BELUM ADA SAMBUNGAN"));self._tg_list.addStretch(1)
        scroll.setWidget(container);v.addWidget(scroll)
        v.addWidget(QLabel("TAMBAH SAMBUNGAN"))
        v.addWidget(QLabel("NAMA SAMBUNGAN"))
        name=QLineEdit();name.setPlaceholderText("Nama untuk mengenali sambungan");name.setMaxLength(80);v.addWidget(name)
        v.addWidget(QLabel("TOKEN BOT"))
        token=QLineEdit();token.setEchoMode(QLineEdit.Password);token.setPlaceholderText("Masukkan token bot");v.addWidget(token)
        v.addWidget(QLabel("CHAT ID"))
        chat=QLineEdit();chat.setPlaceholderText("Chat ID tujuan");v.addWidget(chat)
        status=QLabel("MEMERIKSA STATUS...");status.setWordWrap(True);status.setStyleSheet("color:#ffc857;")
        submit=QPushButton("SUBMIT");submit.setToolTip("Kirim satu pesan uji; simpan jika berhasil")
        v.addWidget(submit);v.addWidget(status)
        note=QLabel("Notifikasi ke semua sambungan aktif. Token disimpan lokal; kirim /start ke bot sebelum uji.")
        note.setWordWrap(True);v.addWidget(note)
        self._tg_dlg,self._tg_token,self._tg_chat,self._tg_name=dlg,token,chat,name
        self._tg_status,self._tg_submit=status,submit
        self._tg_submitted=False
        def send():
            if not self.active_port or not self._ui_engine_ok:
                status.setText("ENGINE S4 OFFLINE — PENGATURAN TIDAK DIKIRIM");return
            tok,cid,port=token.text().strip(),chat.text().strip(),self.active_port
            if not tok or not cid:
                status.setText("ISI TOKEN BOT DAN CHAT ID");return
            self._tg_submitted=True;self._tg_fetch_seq+=1
            submit.setEnabled(False);status.setText("MENGIRIM PESAN UJI...")
            threading.Thread(target=self._telegram_submit_bg,args=(port,tok,cid,generation,name.text().strip()),daemon=True).start()
        submit.clicked.connect(send)
        if self.active_port and self._ui_engine_ok:
            self._telegram_refresh()
        else:status.setText("ENGINE S4 OFFLINE")
        dlg.exec();token.clear();chat.clear();self._tg_dlg=None

    def _telegram_refresh(self):
        if not getattr(self,"_tg_dlg",None) or not self.active_port or not self._ui_engine_ok:return
        self._tg_fetch_seq+=1
        threading.Thread(target=self._telegram_status_bg,args=(self.active_port,self._tg_generation,self._tg_fetch_seq),daemon=True).start()

    def _telegram_status_bg(self, port, generation, seq):
        body,code=self.client._get(port,"/api/telegram_status",timeout=3)
        try:result=json.loads(body) if code==200 else {"state":"STATUS TIDAK TERSEDIA"}
        except ValueError:result={"state":"STATUS TIDAK TERSEDIA"}
        result["generation"]=generation;result["seq"]=seq;self.sig.telegram_status.emit(result)

    def _telegram_status(self, result):
        if not getattr(self,"_tg_dlg",None) or result.get("generation")!=self._tg_generation or result.get("seq")!=self._tg_fetch_seq or self._tg_submitted:return
        lay=self._tg_list
        while lay.count():
            item=lay.takeAt(0)
            if item.widget():item.widget().deleteLater()
        links=result.get("connections") or []
        if not links:lay.addWidget(QLabel("BELUM ADA SAMBUNGAN"))
        for link in links:
            row=QWidget();box=QHBoxLayout(row);box.setContentsMargins(3,3,3,3)
            info=QLabel("%s  |  %s\n%s · %s" % (link.get("name","—"),link.get("chat_masked","—"),
                   "AKTIF" if link.get("enabled") else "NONAKTIF",link.get("state","—")))
            info.setTextFormat(Qt.PlainText);info.setWordWrap(True);box.addWidget(info,1)
            toggle=QPushButton("MATIKAN" if link.get("enabled") else "AKTIFKAN")
            delete=QPushButton("HAPUS"); ident=link.get("id")
            toggle.clicked.connect(lambda _checked=False, i=ident, a=('disable' if link.get('enabled') else 'enable'):self._telegram_change(i,a))
            delete.clicked.connect(lambda _checked=False, i=ident:self._telegram_change(i,'delete'))
            box.addWidget(toggle);box.addWidget(delete);lay.addWidget(row)
        lay.addStretch(1)
        if not links or self._tg_status.text()=="MEMERIKSA STATUS...":
            self._tg_status.setText(str(result.get("state","STATUS TIDAK TERSEDIA")))

    def _telegram_change(self, ident, action):
        if self._tg_submitted or not self.active_port or not self._ui_engine_ok:return
        if action=='delete' and QMessageBox.question(self._tg_dlg,"Hapus sambungan", "Hapus sambungan Telegram ini?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self._tg_submitted=True;self._tg_fetch_seq+=1;self._tg_submit.setEnabled(False)
        self._tg_status.setText("MENYIMPAN PERUBAHAN...")
        threading.Thread(target=self._telegram_change_bg,args=(self.active_port,ident,action,self._tg_generation),daemon=True).start()

    def _telegram_change_bg(self,port,ident,action,generation):
        body,code=self.client._post(port,"/api/telegram_change",{"id":ident,"action":action},timeout=5)
        try:result=json.loads(body) if code==200 else {"ok":False,"message":"ENGINE TIDAK MERESPONS"}
        except ValueError:result={"ok":False,"message":"RESPONS TIDAK VALID"}
        result['generation']=generation;result['operation']='change';self.sig.telegram_done.emit(result)

    def _telegram_submit_bg(self, port, token, chat, generation, name=''):
        body,code=self.client._post(port,"/api/telegram_submit",{"token":token,"chat_id":chat,"name":name},timeout=15)
        try:result=json.loads(body) if code==200 else {"ok":False,"message":"ENGINE TIDAK MERESPONS"}
        except ValueError:result={"ok":False,"message":"RESPONS TIDAK VALID"}
        result['generation']=generation;result['operation']='submit';self.sig.telegram_done.emit(result)

    def _telegram_done(self, result):
        if not getattr(self,"_tg_dlg",None) or result.get("generation")!=self._tg_generation:return
        self._tg_submitted=False;self._tg_submit.setEnabled(True)
        self._tg_status.setText(str(result.get("message","GAGAL")))
        if result.get("ok") and result.get('operation')=='submit':
            self._tg_token.clear();self._tg_chat.clear();self._tg_name.clear()
        self._telegram_refresh()

    def _halt(self):
        # Toggle tidak idempotent: hanya kirim satu kali ke engine aktif,
        # jangan retry ke port lain jika respons timeout.
        if self._halt_pending or not self.active_port or not self._ui_engine_ok:
            return
        self._halt_pending = True
        self.btn_halt.setEnabled(False)
        port = self.active_port
        threading.Thread(target=self._halt_bg, args=(port,), daemon=True).start()

    def _halt_bg(self, port):
        try:
            ok = bool(self.client.halt(port))
        except Exception:
            ok = False
        self.sig.halt_done.emit(ok)

    def _halt_done(self, ok):
        self._halt_pending = False
        if not ok:
            self._set_lot_info("STATUS SISTEM BELUM PASTI — cek koneksi", AMBER)
        # Tunggu status engine berikutnya; jangan menebak hasil toggle.
        self.btn_halt.setEnabled(bool(self.active_port) and self._ui_engine_ok)

    def _try_pw(self):
        if self.client.login(self.active_port or self.ports[0],
                             self.ent_pw.text()):
            self.ent_pw.setText("")

    def _pulse(self):
        self._ph = not self._ph
        col = getattr(self, "_led_col", AMBER)
        self.led.set_col(col, self._ph)

    def _anim_tick(self):
        # sapuan gauge menuju skor target (ease-out)
        tgt = self.g_sc
        if abs(tgt - self.g_disp) > 0.05:
            self.g_disp += (tgt - self.g_disp) * 0.18
            if abs(tgt - self.g_disp) <= 0.05:
                self.g_disp = tgt
            self.gauge.update()
        # glow kartu: kilat saat nilai berubah + hover
        for _v, _s, card in self.cards:
            want = 20 + card.flash * 26 + (14 if card.hover else 0)
            if abs(card.glow.blurRadius() - want) > 0.5:
                card.glow.setBlurRadius(want)
            if card.flash > 0:
                card.flash = max(0.0, card.flash - 0.12)
        # aurora berjalan
        self.aurora_ph = (self.aurora_ph + 0.02) % 1.0
        self.aurora.update()
        # denyut titik harga live (5 fps)
        self._aph = not getattr(self, "_aph", False)
        self.chart.update()
        self.log_panel.update()
        self.sessw.update()
        if self._aph:
            self.lb_rec.setText("[ REC \u25cf ]")
            self.lb_rec.setStyleSheet("color:%s;font-size:7pt;font-weight:"
                                      "bold;background:transparent;" % RED)
        else:
            self.lb_rec.setText("[ REC   ]")
            self.lb_rec.setStyleSheet("color:%s;font-size:7pt;font-weight:"
                                      "bold;background:transparent;"
                                      % "#4a4f6a")

    # ---- polling ----
    def _poll_loop(self):
        while True:
            data = None
            for port in self.ports:
                cl = EngineClient()
                cl.cookie = self.client.cookie
                body, code = cl._get(port, "/api/status", timeout=2.5)
                if code == 200:
                    try:
                        data = json.loads(body)
                        if not isinstance(data, dict) or data.get("strategy_id") != "S4":
                            self.active_port = None
                            data = {"error": "wrong_engine"}
                            break
                        self.client.cookie = cl.cookie
                        self.active_port = port
                    except ValueError:
                        data = {"error": "offline"}
                    break
                if code == 401:
                    data = {"error": "auth"}
                    self.client.cookie = cl.cookie
                    break
            if data is None:
                data = {"error": "offline"}
            if isinstance(data, dict) and "error" in data:
                self.active_port = None
            self.sig.data.emit(data)
            time.sleep(2.0)

    def _on_data(self, data):
        if isinstance(data, dict) and "error" not in data:
            self._ui_engine_ok = True
            self.snap = data
            self.need_auth = False
            self.ent_pw.setVisible(False)
            self.btn_auth.setVisible(False)
            self._apply(data)
        elif isinstance(data, dict) and data.get("error") == "wrong_engine":
            self._main_switch_offline()
            self._chart_offline_notice("Engine bukan S4 atau versi lama")
            self.led.set_col(RED)
            self.lb_status.setText("ENGINE BUKAN S4 / VERSI LAMA — PERIKSA PORT 8082")
            self.lb_status.setStyleSheet("color:%s;font-size:10pt;font-weight:bold;background:transparent;" % RED)
        elif isinstance(data, dict) and data.get("error") == "auth":
            self._main_switch_offline()
            self._chart_offline_notice("Akses chart ditolak; data terakhir")
            if not self.need_auth:
                self.need_auth = True
                self.lb_status.setText(
                    "AKSES DITOLAK \u2014 ISI PASSWORD LALU TEKAN [PASSWORD]")
                self.lb_status.setStyleSheet(
                "color:%s;font-size:10pt;font-weight:bold;background:"
                "transparent;" % RED)
                self.led.set_col(RED)
                self.ent_pw.setVisible(True)
                self.btn_auth.setVisible(True)
        else:
            self._main_switch_offline()
            self._chart_offline_notice("Engine offline; data chart terakhir")
            self.led.set_col(RED)
            self.lb_status.setText(
                "ENGINE OFFLINE \u2014 JALANKAN MULAI_SEMUA.BAT DULU")
            self.lb_status.setStyleSheet(
                "color:%s;font-size:10pt;font-weight:bold;background:"
                "transparent;" % RED)

    def _set_halt_appearance(self, state):
        if self.btn_halt.property("hstate") == state:
            return
        colors = {"on":"#a9ffcf", "off":"#ff9dac", "offline":"#a8adba"}
        self.btn_halt.setProperty("hstate", state)
        self.btn_halt.setIcon(QIcon() if state == "offline" else _power_icon(colors[state]))
        style=self.btn_halt.style();style.unpolish(self.btn_halt);style.polish(self.btn_halt)

    def _main_switch_offline(self):
        self._ui_engine_ok = False
        self.ent_lot.setEnabled(False)
        self.btn_lot.setEnabled(False)
        self.btn_halt.setEnabled(False)
        self.btn_halt.setText("OFFLINE")
        self._set_halt_appearance("offline")
        self.btn_halt.setToolTip("Status sistem tidak diketahui: engine offline")
        for _key, (_frame, value) in self.ch.items():
            value.setText("OFFLINE / TIDAK DIKETAHUI")
            value.setStyleSheet("color:%s;background:transparent;" % RED)
        for value in self.lb_mods.values():
            value.setText("[--]")
            value.setStyleSheet("color:#a8a9b4;background:#31333f;border-radius:7px;font-size:8pt;font-weight:bold;padding:2px 5px;")
        self.lb_system_footer.setText("STATUS SISTEM TIDAK DIKETAHUI — OFFLINE")
        self.lb_modules_footer.setText("STATUS MODUL TIDAK DIKETAHUI — OFFLINE")
        self.sess_info = {k: (None, "OFFLINE") for k in ("SYDNEY", "TOKYO", "LONDON", "NEW YORK")}
        self.sessw.refresh()

    def _chart_offline_notice(self, message):
        top = dict(getattr(self.chart, "top", {}) or {})
        top["chart_notice"] = message
        top["chart_message"] = message
        self.chart.set_top(top)

    def _led(self, col):
        self._led_col = col
        self.led.set_col(col)

    # ---- penerapan data ----
    def _apply(self, s):
        # v3.67 ANTI DATA BEKU: snapshot > 120 dtk (engine mati/ditutup)
        # -> kartu harian DIKOSONGKAN + chip engine merah.  Dulu: angka
        # terakhir tetap tampak spt data hidup (keliru disangka belum reset)
        import time as _tm
        _st = s.get("ts") or ""
        try:
            _age = _tm.time() - _tm.mktime(
                _tm.strptime(_st, "%Y-%m-%d %H:%M:%S"))
        except Exception:
            _age = 0.0
        beku = _age > 120.0
        acc = s.get("account") or {}
        m = s.get("metrics") or {}
        rsk = s.get("risk") or {}
        ccy = m.get("account_currency") or "USD"
        mode = s.get("mode", "-")
        conn = s.get("connected")

        self.lb_clock.setText(((s.get("ts_wib")
                                or s.get("ts")
                                or "--:--:--")[11:]) + " WIB")
        _te = s.get("ts_epoch")
        if _te:
            _age = max(0, int(time.time() - float(_te)))
            _ac = "#2ee6a8" if _age <= 15 else ("#f5a623" if _age <= 60 else "#ff2d55")
            _at = "DATA BARU" if _age <= 15 else ("DATA %ds" % _age if _age <= 60 else "DATA LAMA %ds" % _age)
            self.lb_age.setText(_at)
            self.lb_age.setStyleSheet("color:%s;font-size:8pt;font-weight:bold;padding:0 6px;" % _ac)


        chipstyle = ("color:%s;font-size:9pt;font-weight:bold;"
                     "background:transparent;font-family:%s;")
        if beku or s.get("engine_stale"):
            self.ch["PYTHON ENGINE"][1].setText(
                "\u25cf LOOP BEKU — PERIKSA ENGINE")
            self.ch["PYTHON ENGINE"][1].setStyleSheet(
                chipstyle % (RED, MONO))
        else:
            self.ch["PYTHON ENGINE"][1].setText(
                "\u25cf ONLINE v%s" % s.get("version", "-"))
            self.ch["PYTHON ENGINE"][1].setStyleSheet(
                chipstyle % (GRN, MONO))
        _sim_chart = str(mode).upper() == "SIMULASI"
        self.ch["MTS"][1].setText(
            "\u25cf SIMULASI" if _sim_chart else
            ("\u25cf CONNECTED" if conn else "\u25cf OFFLINE"))
        self.ch["MTS"][1].setStyleSheet(
            chipstyle % (AMBER if _sim_chart or not conn else GRN, MONO))
        self.ch["MTS"][0].findChild(QLabel, "chipt").setText(
            s.get("terminal", "MT5"))   # v3.87 (user): tanpa nama server
        self.ch["AKUN"][1].setText("%s #%s" % (mode, acc.get("login", "-")))
        self.ch["AKUN"][1].setStyleSheet(chipstyle % (TX, MONO))
        if s.get("strategy_empty"):
            self.ch["RISK MANAGER"][1].setText("\u25cf OFF — STRATEGI KOSONG")
            self.ch["RISK MANAGER"][1].setStyleSheet(chipstyle % (AMBER, MONO))
        elif rsk.get("halted"):
            self.ch["RISK MANAGER"][1].setText("\u25cf HALTED")
            self.ch["RISK MANAGER"][1].setStyleSheet(chipstyle % (RED, MONO))
        elif rsk.get("pause_until", 0) > 0:
            self.ch["RISK MANAGER"][1].setText("\u25cf PAUSED")
            self.ch["RISK MANAGER"][1].setStyleSheet(chipstyle % (AMBER, MONO))
        else:
            self.ch["RISK MANAGER"][1].setText("\u25cf ACTIVE")
            self.ch["RISK MANAGER"][1].setStyleSheet(chipstyle % (GRN, MONO))
        if s.get("strategy_empty"):
            self.ch["DAILY PROTECTION"][1].setText("\u25cf OFF — LIMIT DINONAKTIFKAN")
            self.ch["DAILY PROTECTION"][1].setStyleSheet(chipstyle % (AMBER, MONO))
            self.ch["WEEKEND GUARD"][1].setText("\u25cf OFF — ENTRY NONAKTIF")
            self.ch["WEEKEND GUARD"][1].setStyleSheet(chipstyle % (AMBER, MONO))
        else:
            self.ch["DAILY PROTECTION"][1].setText(
                "\u25cf LOSS LIMIT" if rsk.get("halted") else "\u25cf STATUS TIDAK DIKETAHUI")
            self.ch["DAILY PROTECTION"][1].setStyleSheet(chipstyle % (RED if rsk.get("halted") else AMBER, MONO))
            self.ch["WEEKEND GUARD"][1].setText("\u25cf STATUS TIDAK DIKETAHUI")
            self.ch["WEEKEND GUARD"][1].setStyleSheet(chipstyle % (AMBER, MONO))

        # tape
        self.tape_segs = []
        for r in s.get("scanner") or []:
            pc = float(r.get("trend_pct", 0) or 0)
            self.tape_segs.append((
                r.get("symbol"), fmt(r.get("price"), r.get("digits", 2)),
                "\u25b2" if pc >= 0 else "\u25bc", "%.2f%%" % abs(pc),
                GRN if pc >= 0 else RED))
        self.tape.update()

        # cards
        rp = lambda v: fmt(abs(float(v or 0)), 0 if abs(float(v or 0)) >= 1000
                           else 2)
        self.eq_hist.append(float(m.get("equity", 0) or 0))
        del self.eq_hist[:-60]
        eqb = float(m.get("equity", 0)) - float(m.get("balance", 0))
        pctb = abs(eqb) / float(m.get("balance") or 1) * 100
        npos = len(s.get("positions") or [])
        _lmt = float(m.get("daily_loss_limit", 0) or 0)
        _luse = (min(100.0, float(m.get("daily_loss", 0) or 0)
                     / _lmt * 100.0) if _lmt > 0 else 0.0)
        card_vals = [
            (mn(m.get("balance"), ccy), AMBER, "SALDO AKUN"),
            (mn(m.get("equity"), ccy), col_for(eqb),
             ("+" if eqb >= 0 else "-") + fmt(pctb, 2) + "% vs saldo"),
            (("+" if float(m.get("daily_profit", 0)) >= 0 else "-")
             + rp(m.get("daily_profit")) + " " + ccy,
             col_for(m.get("daily_profit")),
             "dari %d close profit/TP" % int(m.get("wins", 0) or 0)),
            ("-" + rp(m.get("daily_loss_abs")) + " " + ccy +
             " (" + fmt(m.get("daily_loss"), 2) + "%)", AMBER,
             "dari %d close loss/SL | limit %s%% terpakai" % (
                 int(m.get("losses", 0) or 0), fmt(_luse, 0))),
            (("+" if float(m.get("floating_open", 0)) >= 0 else "-")
             + rp(m.get("floating_open")) + " " + ccy,
             col_for(m.get("floating_open")),
             str(npos) + " posisi jalan (bukan daily)"),
            ("-" + fmt(m.get("drawdown_pct"), 2) + "%", RED,
             "Peak: " + mn(m.get("day_peak"), ccy)),
            ("-" + rp(m.get("commission_today")) + " " + ccy, TX,
             ("Akun KOMISI - fee asli broker"
              if m.get("comm_mode") == "KOMISI" else
              ("Akun SPREAD - tanpa komisi"
               if m.get("comm_mode") == "SPREAD" else "menunggu deal..."))),
            (str(npos), CY,
             ("+" if float(m.get("floating", 0)) >= 0 else "-")
             + rp(m.get("floating")) + " " + ccy + " Float"),
        ]
        if beku:
            # kartu harian (PROFIT/LOSS/DRAWDOWN/KOMISI) dikosongkan --
            # jangan tampilkan angka lama spt data hidup
            for _i in (2, 3, 5, 6):
                card_vals[_i] = ("-", RED, "DATA BEKU %s - engine offline, "
                                 "jalankan bat" % (_st[11:16] or "--:--"))
        for (val, sub, card), (v0, _c, s0) in zip(self.cards, card_vals):
            if val.text() != v0:
                card.flash = 1.0
            val.setText(v0)
            sub.setText(s0)
            card.barw.update()
            if card.spark:
                card.spark.update()

        # scanner
        rows = s.get("scanner") or []
        st_col = {"TRADING": AMBER, "READY": GRN, "HOLD": CY, "BLOCKED": TX,
                  "WAIT": TX}
        # v4.47 (user): JAGA POSISI SCROLL -- dulu tabel pair dibangun
        # ulang total tiap refresh (setRowCount(0) -> insert ulang semua
        # baris) -> scrollbar vertikal jatuh ke 0 terus, scroll ke bawah
        # selalu kembali ke atas.  Simpan posisi sebelum rebuild,
        # kembalikan tepat sesudahnya.
        _vsb = self.tv.verticalScrollBar()
        _vprev = _vsb.value()
        keep = []
        self.tv.setRowCount(0)
        i = 0
        for r in rows:
            _tabc = _TAB_CAT.get(self.tab, self.tab)
            if self.tab != "ALL" and cat_of(r.get("symbol")) != _tabc:
                continue
            i += 1
            sig = r.get("signal", "-") if float(r.get("score", 0) or 0) >= 70 \
                else "-"
            tb = int(round(float(r.get("trend_pct", 0) or 0)))
            stag = r.get("status", "WAIT")
            stag = "WAIT" if stag == "SNIPER_WAIT" else stag
            if stag not in st_col:
                stag = "WAIT"
            sc = float(r.get("score", 0) or 0)
            reg = (r.get("regime") or "-").split(" ")[0]
            swv = "ON" if r.get("sw") else "OFF"
            self._sw_map[r.get("symbol")] = bool(r.get("sw"))
            ulot = float(r.get("lot_draft") or 0.0)
            self._lot_map[r.get("symbol")] = ulot
            lotv = ("%g" % ulot) if ulot > 0 else "-"
            vals = ("%02d" % i, r.get("symbol"),
                    fmt(r.get("price"), r.get("digits", 2)), r.get("spread"),
                    reg, sig, "%.0f%%" % sc, str(tb) + "%", stag, swv, lotv)
            r0 = self.tv.rowCount()
            self.tv.insertRow(r0)
            for c0, v0 in enumerate(vals):
                if c0 == 10:
                    # v4.37 (user): tombol LOT -- klik = dialog isi lot
                    lotbtn = QPushButton(str(v0))
                    lotbtn.setStyleSheet(_LOT_QSS)
                    lotbtn.setEnabled(self._ui_engine_ok and not s.get("lot_draft_error",True))
                    lotbtn.setToolTip("Lot DRAFT, belum valid broker dan belum mengaktifkan entry")
                    lotbtn.setCursor(Qt.PointingHandCursor)
                    lotbtn.clicked.connect(
                        lambda _c=False, s=r.get("symbol"),
                        u=ulot, w=lotbtn: self._edit_lot(s, u, w))
                    self.tv.setCellWidget(r0, 10, lotbtn)
                    continue
                if c0 == 9:
                    # v4.36 (user): tombol SW dgn BORDER -- ON hijau,
                    # OFF merah; klik tombol = toggle langsung
                    btn = QPushButton(str(v0))
                    btn.setStyleSheet(_SW_ON if r.get("sw") else _SW_OFF)
                    btn.setCursor(Qt.PointingHandCursor)
                    btn.clicked.connect(
                        lambda _c=False, s=r.get("symbol"),
                        cur=bool(r.get("sw")), w=btn:
                        self._toggle_sw(s, not cur, w))
                    self.tv.setCellWidget(r0, 9, btn)
                    continue
                it = QTableWidgetItem(str(v0))
                it.setFont(mono(8, c0 == 1))
                it.setForeground(QColor(st_col.get(stag, TX))
                                 if c0 in (5, 8) else QColor(TX))
                self.tv.setItem(r0, c0, it)
            keep.append(r.get("symbol"))
        if self.sel_sym and self.sel_sym in keep:
            want = keep.index(self.sel_sym)
            # hanya re-select bila barisnya benar-benar pindah -- dulu
            # selectRow dipanggil tiap tick dan menggeser scroll
            if self.tv.currentRow() != want:
                self.tv.selectRow(want)
        # posisi scroll user DIJAGA (clamp ke tinggi tabel baru)
        _vsb.setValue(min(_vprev, _vsb.maximum()))
        self._apply_lot_panel(s)

        # confluence + chart
        self._apply_cf(s)

        # positions
        self.tvp.setRowCount(0)
        for j, pp in enumerate(s.get("positions") or []):
            digits = pp.get("digits") or 2
            vals = ("%02d" % (j + 1), pp.get("symbol"), pp.get("type"),
                    "%.2f" % float(pp.get("lot", 0) or 0),
                    fmt(pp.get("entry"), digits),
                    fmt(pp.get("sl"), digits) if pp.get("sl") else "-",
                    fmt(pp.get("tp"), digits) if pp.get("tp") else "-",
                    "", fmt(pp.get("price"), digits),
                    ("+" if float(pp.get("pl", 0) or 0) >= 0 else "")
                    + fmt(pp.get("pl")), "-",
                    "Trailing" if pp.get("trailing") else "Open")
            r0 = self.tvp.rowCount()
            self.tvp.insertRow(r0)
            plcol = GRN if float(pp.get("pl", 0) or 0) >= 0 else RED
            for c0, v0 in enumerate(vals):
                it = QTableWidgetItem(str(v0))
                it.setFont(mono(8))
                it.setForeground(QColor(plcol) if c0 in (1, 2, 9)
                                 else QColor(TX))
                self.tvp.setItem(r0, c0, it)
        for w0 in self.lb_post.findChildren(QLabel):
            if w0.text().startswith("ACTIVE POSITIONS") or \
                    "POSITIONS" in w0.text():
                w0.setText("ACTIVE POSITIONS (%d)" % npos)

        # log
        html = []
        for ln in list(s.get("log") or [])[::-1]:
            tag = (ln.get("tag") or "INFO").upper()
            col = LOG_TAG_COL.get(tag, "#9aa2c8")
            html.append("<span style='color:#3f7a5c'>[%s]</span> "
                        "<span style='color:%s'>[ %s ]</span> "
                        "<span style='color:#a9ffd0'>%s</span>" % (
                            ln.get("ts", ""), col, tag,
                            (ln.get("msg", "") or "")))
        html.append("<span style='color:%s'>root@rbt-fx:~$ \u258a</span>"
                    % GOLD)
        self.txt.setHtml("<br>".join(html))

        # sessions
        try:
            epoch = float(s.get("ts_epoch") or time.time())
            utc = time.gmtime(epoch)
            wib = time.gmtime(epoch + 7 * 3600)
        except (ValueError, TypeError, OverflowError, OSError):
            epoch = time.time()
            utc = time.gmtime(epoch)
            wib = time.gmtime(epoch + 7 * 3600)
        self.hr = utc.tm_hour + utc.tm_min / 60.0  # sesi dihitung dalam UTC
        hh, mm = wib.tm_hour, wib.tm_min
        for k in ("SYDNEY", "TOKYO", "LONDON", "NEW YORK"):
            v = (s.get("sessions") or {}).get(k) or {}
            op = v.get("open")
            # Data hilang/beku bukan bukti pasar tutup.
            if not isinstance(op, bool) or beku or s.get("engine_stale"):
                op = None
            self.sess_info[k] = (op, "%02d:%02d" % (hh, mm))
        self.sessw.refresh()

        # Label bersumber status nyata, bukan contoh statis dari mockup.
        self.lb_system_footer.setText("MODE SIMULASI" if _sim_chart else "STATUS SISTEM TERKINI")
        self.lb_modules_footer.setText("STRATEGI KOSONG · ENTRY & EXIT OTOMATIS OFF"
            if s.get("strategy_empty") else "STATUS MODUL SISTEM")
        # modules
        mods = s.get("modules") or {}
        keymap = {"SCANNER": "scanner", "STRATEGY": "strategy",
                  "RISK MANAGER": "risk", "TRADE ENGINE": "trade",
                  "TRAILING SYSTEM": "trailing", "NEWS FILTER": "news"}
        for nm, lbv in self.lb_mods.items():
            on = bool(mods.get(keymap.get(nm, nm.lower()), False))
            lbv.setText("[BEKU]" if s.get("engine_stale") and on else
                        ("[ON]" if on else "[OFF]"))
            fg, bg = (("#ffffff", "#a32942") if s.get("engine_stale") and on else
                      (("#071811", "#2ee6a8") if on else ("#e6e8f0", "#555968")))
            lbv.setStyleSheet("color:%s;background:%s;border-radius:7px;font-size:8pt;"
                              "font-weight:bold;padding:2px 5px;" % (fg,bg))

        # account + info
        up = int(s.get("uptime_min", 0) or 0)
        upt = ((str(up // 1440) + "D ") if up >= 1440 else "") + \
              "%02d:%02d" % (up // 60 % 24, up % 60)
        self.lb_info.setText(
            "UPTIME %s  \u25c6  PING %s ms  \u25c6  LOOP %s ms  \u25c6  %d PAIRS  \u25c6  v%s" % (
                upt, s.get("ping_ms", "-"), s.get("loop_ms", "-"),
                len(rows), s.get("version", "-")))

        # statusline: HTTP dapat hidup meskipun loop engine telah berhenti.
        if s.get("engine_stale"):
            msg, c0 = "ENGINE BEKU — PERIKSA KONEKSI / RESTART S4", RED
        elif rsk.get("manual_halt"):
            msg, c0 = (("SISTEM OFF — STRATEGI KOSONG; ENTRY & EXIT OTOMATIS OFF", AMBER)
                       if s.get("strategy_empty") else
                       ("MANUAL HALT — NO NEW ORDERS", RED))
        elif (s.get("s4_shadow") or {}).get("phase") in ("SHADOW", "BLOCKED"):
            msg, c0 = "S4 SHADOW — ANALISA SAJA; ENTRY & EXIT OTOMATIS OFF", AMBER
        elif s.get("strategy_empty"):
            msg, c0 = "SISTEM ON — STRATEGI KOSONG; ENTRY & EXIT OTOMATIS OFF", AMBER
        elif rsk.get("halted"):
            msg, c0 = "TRADING HALTED \u2014 DAILY LOSS LIMIT ACTIVE", RED
        elif conn:
            msg, c0 = "ALL SYSTEMS OPERATIONAL [%s]" % mode, GRN
        else:
            msg, c0 = "LINK DOWN - RETRYING...", AMBER
        self.lb_status.setText(msg)
        self.lb_status.setStyleSheet("color:%s;font-size:10pt;font-weight:"
                                     "bold;background:transparent;" % c0)
        self._led(c0)
        # v3.95: label tombol = STATUS (bukan aksi): jalan=ON, halt=OFF
        empty = bool(s.get("strategy_empty"))
        halted = bool(rsk.get("manual_halt"))
        self.btn_halt.setEnabled(not self._halt_pending and bool(self.active_port)
                                 and self._ui_engine_ok)
        self.btn_halt.setText("OFF" if halted else "ON")
        self.btn_halt.setToolTip(
            ("Sistem %s. Strategi kosong: entry dan exit otomatis tetap OFF."
             % ("OFF" if halted else "ON")) if empty else
            ("TRADING BERHENTI (MANUAL HALT) — klik untuk ON lagi"
             if halted else
             "TRADING AKTIF — klik untuk HALT (hentikan order baru)"))
        self._set_halt_appearance("off" if halted else "on")
        if not self._ui_engine_ok:
            self._main_switch_offline()
        # v3.96: versi di judul window (bukti update terlihat)
        _v = str(s.get("version") or "")
        if _v and getattr(self, "_vttl", "") != _v:
            self._vttl = _v
            self.setWindowTitle("RBT FX :: TRADING ALGO SYSTEM  v" + _v)
        # v3.97: dashboard IKUT dimuat ulang bila versi engine
        # berubah (proses dashboard terpisah dr engine -- engine yang
        # lama tidak akan pernah memuat kode baru sendiri)
        if _v:
            if not getattr(self, "_boot_ver", ""):
                self._boot_ver = _v
            elif (_v != self._boot_ver
                    and not getattr(self, "_restarting", False)):
                self._restarting = True
                self.lb_status.setText(
                    "ENGINE v" + _v + " TERPASANG - DASHBOARD DIMUAT "
                    "ULANG OTOMATIS...")
                _rbt_self_exec()

    # ---- v4.49 (user): ganti timeframe chart M1..MN, candle ASLI ----
    def _set_tf(self, tf):
        self.tf = tf
        self.lb_chtf.setText(" %s " % tf)
        for t0, b0 in self._tf_btns.items():
            b0.setChecked(t0 == tf)
        self.chart.zoom = 1.0              # ganti TF = fit semua
        self.chart._reset_pan()
        self._apply_cf(self.snap)          # refresh segera (snapshot ada)

    def _fetch_chart(self, sym, tf):
        """Candle ASLI dari engine: /api/chart?sym=&tf= (MT5 M1..MN)."""
        p = self.active_port
        if not p:
            return None
        self._last_chart_meta = {}
        self._last_chart_error = ""
        try:
            body, code = self.client.chart(p, sym, tf)
            if code != 200:
                return None
            j = json.loads(body)
            if not j.get("ok"):
                self._last_chart_error = str(j.get("error") or "Data belum tersedia")[:180]
                return None
            if str(j.get("symbol", "")).upper() != sym.upper() or str(j.get("tf", "")).upper() != tf.upper():
                self._last_chart_error = "Respons simbol/timeframe tidak sesuai"
                return None
            # Status dan chart harus berasal dari jenis sumber yang sama;
            # cegah race saat engine berpindah dari simulasi ke terminal.
            snap = getattr(self, "snap", {}) or {}
            mode = str(snap.get("mode", "")).upper()
            terminal = str(snap.get("terminal", "")).upper()
            source = str(j.get("source", "")).upper()
            if source and ((mode == "SIMULASI" and source != "SIMULASI") or
                           (mode == "LIVE" and (source == "SIMULASI" or
                            (terminal in ("MT4", "MT5") and source != terminal)))):
                return None
            ohlc = j.get("ohlc") or []
            last_ts = None
            for row in ohlc:
                if len(row) < 5:
                    return None
                ts = int(row[0])
                op, hi, lo, close = [float(v) for v in row[1:5]]
                if ts <= 0 or ts > 4102444800 or not all(math.isfinite(v) for v in (op, hi, lo, close)) \
                        or hi < max(op, close, lo) or lo > min(op, close, hi) \
                        or (last_ts is not None and ts <= last_ts):
                    return None
                last_ts = ts
            if len(ohlc) < 2:
                return None
            self._last_chart_meta = {"source": source,
                                     "broker_symbol": j.get("broker_symbol", sym)}
            return ohlc
        except Exception:
            return None

    def _tf_refresh(self, top):
        """Setiap TF berasal dari endpoint TF yang sama, bukan data scan M5."""
        if not top:
            return
        sym = top.get("symbol", "-")
        now = time.time()
        snap = getattr(self, "snap", {}) or {}
        acc = snap.get("account") or {}
        # Cache simulasi, broker/server/akun berbeda tidak boleh bercampur.
        key = (self.active_port, sym, self.tf, snap.get("mode"),
               snap.get("terminal"), acc.get("server"), acc.get("login"))
        hit = self._tf_cache.get(key)
        notice = ""
        meta = {}
        if hit and now - hit[1] < 5.0:
            ohlc, meta = hit[0], hit[2]
        else:
            ohlc = self._fetch_chart(sym, self.tf)
            if ohlc:
                meta = getattr(self, "_last_chart_meta", {})
                self._tf_cache[key] = (ohlc, now, meta)
            elif hit:
                ohlc, meta = hit[0], hit[2]
                notice = "Data %s %s tersimpan %ds; pembaruan gagal" % (
                    sym, self.tf, max(0, int(now - hit[1])))
            else:
                ohlc = []
                notice = getattr(self, "_last_chart_error", "") or "Data %s %s belum tersedia" % (sym, self.tf)
        self._tf_key = key
        t2 = dict(top)
        t2["ohlc"] = ohlc
        t2["chart_notice"] = notice
        t2["chart_message"] = notice
        broker_sym = str(meta.get("broker_symbol") or sym)
        src = str(meta.get("source") or snap.get("terminal") or "")
        server = str(acc.get("server") or "")
        t2["chart_source_kind"] = src
        t2["chart_source"] = " | ".join(x for x in (
            src, broker_sym, server, "SERVER MT4" if src == "MT4" else "WIB") if x)
        self.chart.set_top(t2)

    def _apply_cf(self, s):
        rows = s.get("scanner") or []
        top = None
        if self.sel_sym:
            for r in rows:
                if r.get("symbol") == self.sel_sym:
                    top = r
                    break
        if top is None and s.get("confluence"):
            cs = s["confluence"].get("symbol")
            for r in rows:
                if r.get("symbol") == cs:
                    top = r
                    break
        if top is None and rows:
            top = rows[0]
        # v4.41: baris terpilih sesaat TANPA candle (NO-DATA / fetch MT5
        # gagal) -> pakai baris ber-candle lain; chart TIDAK pernah kosong
        if top is not None and not self.sel_sym and not (top.get("ohlc") or []):
            for r in rows:
                if r.get("ohlc"):
                    top = r
                    break
        if not top:
            return
        self.cf_top = top
        sym, sig, sc = top.get("symbol", "-"), top.get("signal", "-"), \
            float(top.get("score", 0) or 0)
        status = top.get("status", "")
        self.lb_cfsym.setText("( %s - %s )" % (sym, sig if sc >= 70 else "-"))
        cc = (GRN if sig == "BUY" else RED) if sc >= 70 else \
            (AMBER if sc >= 55 else DIM2)
        self.g_sc = sc
        self.g_cc = cc
        self.gauge.update()
        self.lb_score.setText("%.0f%%" % sc)
        self.lb_score.setStyleSheet("color:%s;font-size:12pt;font-weight:"
                                    "bold;background:transparent;" % cc)
        valid = status in ("READY", "TRADING")
        vcol = (GRN if sig == "BUY" else RED) if valid else AMBER
        self.lb_verdict.setText(
            ("BUY \u25b2" if sig == "BUY" else "SELL \u25bc") if valid
            else "WAIT")
        self.lb_verdict.setStyleSheet(
            "color:%s;background:%s;border:1px solid %s;border-radius:6px;"
            "padding:2px 12px;" % (vcol, PAN2, vcol))
        self.lb_valid.setText(
            "[ ENTRY VALID ]" if valid else
            ("[ HOLD - CARI MOMEN ]" if status == "SNIPER_WAIT"
             else "[ STAND BY ]"))
        self.lb_valid.setStyleSheet(
            "color:%s;font-size:9pt;font-weight:bold;background:transparent;"
            % (GRN if valid else (AMBER if status == "SNIPER_WAIT" else DIM)))
        # v3.91: teks ">> ..." tidak ditampilkan lagi (permintaan user)
        self.lb_why.setText("")
        self.bars.update()
        self._tf_refresh(top)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=None,
                    help="paksa port engine (default 8082 (S4))")
    ap.add_argument("--shot", default=None,
                    help="screenshot ke file lalu keluar (mode uji)")
    args = ap.parse_args()
    ports = [args.port] if args.port else PORTS
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    d = Dash(ports=ports, shot=args.shot)
    d.show()

    def shot_now():
        pix = d.grab()
        pix.save(args.shot)
        print("SHOT SAVED", args.shot)
        app.quit()

    if args.shot:
        QTimer.singleShot(8000, shot_now)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
