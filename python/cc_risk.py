"""Statistik harian dashboard; tidak melakukan aturan atau manajemen trading."""
import calendar
import json
import os
import time

DAY_FILE = "data/cc_day.json"

def _day_date(tz_off=7.0, now=None):
    now = time.time() if now is None else now
    return time.strftime("%Y-%m-%d", time.gmtime(now + float(tz_off) * 3600))

def _eff_comm_usd(broker, cfg, usd_rate):
    f = getattr(broker, "eff_comm_usd_per_lot", None)
    if callable(f):
        try:
            return float(f(cfg, usd_rate))
        except Exception:
            pass
    return float((cfg or {}).get("commission_per_lot_usd", 0.0))

class RiskGuard:
    """Nama kompatibilitas lama, hanya catatan statistik."""
    def __init__(self, cfg, broker, log=print, day_file=DAY_FILE):
        self.broker, self.log, self.day_file = broker, log, day_file
        self.tz_off = float(cfg.get("day_tz_offset", 7.0))
        self.day = self.day_start_balance = self.peak_equity = self.peak_bal = None
        self.consec_losses = 0
        self.pause_until = 0.0  # kompatibilitas status, tidak ada jeda otomatis
        try:
            with open(day_file, encoding="utf-8") as f: d = json.load(f)
            if d.get("date") == _day_date(self.tz_off):
                self.day = d["date"]
                self.day_start_balance = float(d["balance"])
                self.peak_equity = float(d.get("peak", 0)) or None
                self.peak_bal = float(d.get("peak_bal", 0)) or None
                self.consec_losses = int(d.get("consec_losses", 0))
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def _save_day(self):
        try:
            os.makedirs(os.path.dirname(self.day_file) or ".", exist_ok=True)
            # Pertahankan field lama sebagai data; tidak pernah dipakai untuk trading.
            try:
                with open(self.day_file, encoding="utf-8") as f:
                    saved = json.load(f)
                if not isinstance(saved, dict):
                    saved = {}
            except (OSError, ValueError):
                saved = {}
            saved.update({"date": self.day, "balance": self.day_start_balance,
                          "peak": self.peak_equity, "peak_bal": self.peak_bal,
                          "consec_losses": self.consec_losses})
            with open(self.day_file, "w", encoding="utf-8") as f:
                json.dump(saved, f)
        except OSError:
            pass

    def ensure_day(self):
        today = _day_date(self.tz_off)
        if self.day != today or self.day_start_balance is None:
            self.day = today
            self.day_start_balance = float(self.broker.account().get("balance", 0.0))
            self.peak_equity = self.peak_bal = self.day_start_balance
            self.consec_losses = 0
            self._save_day()

    def day_since(self):
        self.ensure_day()
        return calendar.timegm(time.strptime(self.day, "%Y-%m-%d")) - self.tz_off * 3600

    def note_closed(self, symbol, pl, now=None):
        self.ensure_day()
        self.consec_losses = 0 if pl > 0 else self.consec_losses + 1
        self._save_day()

    def daily_status(self, equity, realized=None, balance=None):
        self.ensure_day()
        equity = float(equity)
        if self.peak_equity is None or equity > self.peak_equity:
            self.peak_equity = equity
            self._save_day()
        if balance is not None and (self.peak_bal is None or float(balance) > self.peak_bal):
            self.peak_bal = float(balance)
            self._save_day()
        dd = max(0.0, (self.peak_equity - equity) / self.peak_equity * 100) if self.peak_equity else 0.0
        dd_bal = max(0.0, (self.peak_bal - float(balance)) / self.peak_bal * 100) if balance is not None and self.peak_bal else dd
        loss = max(0.0, -float(realized)) if realized is not None else max(0.0, self.day_start_balance - equity)
        loss_closed = max(0.0, -float(realized)) if realized is not None else 0.0
        pct = loss / self.day_start_balance * 100 if self.day_start_balance else 0.0
        pct_closed = loss_closed / self.day_start_balance * 100 if self.day_start_balance else 0.0
        return {"day_start": self.day_start_balance, "limit": 0.0, "halted": False,
                "soft_limit": 0.0, "soft_hit": False, "reason": "",
                "loss_abs": round(loss, 2), "loss_pct": round(pct, 2),
                "dd_pct": round(dd, 2), "peak": round(float(self.peak_equity or 0), 2),
                "loss_abs_closed": round(loss_closed, 2), "loss_pct_closed": round(pct_closed, 2),
                "dd_bal_pct": round(dd_bal, 2), "peak_bal": round(float(self.peak_bal or 0), 2),
                "limit_used_pct": 0.0, "since": self.day_since()}
