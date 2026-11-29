"""Prinsip filter S4 untuk simulasi: tanpa broker, jadwal, atau eksekusi.

Jadwal dan daftar news harus disediakan/ditandai lengkap oleh pengguna nanti.
Modul ini BELUM dipanggil engine, tidak menutup posisi dan tidak mengirim order.
"""
from datetime import datetime, timedelta, timezone
import math

WEEK_MIN = 7 * 24 * 60
WIB = timezone(timedelta(hours=7))


def _ts(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0:
        raise ValueError('WAKTU_INVALID')
    return n


def _minute(day, text):
    if isinstance(day, bool) or not isinstance(day, int) or not 0 <= day <= 6:
        raise ValueError('HARI_INVALID')
    if not isinstance(text, str) or len(text) != 5 or text[2] != ':':
        raise ValueError('JAM_INVALID')
    h, m = int(text[:2]), int(text[3:])
    if not 0 <= h < 24 or not 0 <= m < 60:
        raise ValueError('JAM_INVALID')
    return day * 1440 + h * 60 + m


def weekend_check(now, schedule):
    """Jadwal WIB per instrumen; unknown -> entry diblokir.

    Hari 0=Senin..6=Minggu. Tandai 24/7 secara eksplisit, bukan menebak.
    Menggunakan detik dan rentang tertutup di awal / terbuka saat buka.
    """
    try:
        now = _ts(now)
        if not isinstance(schedule, dict):
            raise ValueError('JADWAL_TIDAK_TERSEDIA')
        if schedule.get('always_open') is True:
            return {'allow_entry': True, 'reason': 'PASAR_24_JAM'}
        if schedule.get('always_open') is not False:
            raise ValueError('JADWAL_TIDAK_TERSEDIA')
        close = _minute(schedule['close_day'], schedule['close_time']) * 60
        op = _minute(schedule['open_day'], schedule['open_time']) * 60
        week = WEEK_MIN * 60
        market_closed = (op - close) % week
        # Bila jeda + buffer menutup seminggu penuh, jangan dianggap aman.
        if market_closed == 0 or market_closed + 7200 >= week:
            raise ValueError('JADWAL_TIDAK_VALID')
        dt = datetime.fromtimestamp(now, WIB)
        sec = dt.weekday() * 86400 + dt.hour * 3600 + dt.minute * 60 + dt.second + dt.microsecond/1e6
        start = (close - 7200) % week
        blocked = (sec - start) % week < (op - start) % week
        return {'allow_entry': not blocked, 'reason': 'WEEKEND_BLOCK' if blocked else 'PASAR_TERJADWAL'}
    except (KeyError, ValueError, TypeError, OverflowError, OSError):
        return {'allow_entry': False, 'reason': 'JADWAL_TIDAK_VALID'}


def news_check(now, coverage_start, coverage_end, events, currencies):
    """Return keputusan indikatif, termasuk apakah ada news T-30 yg valid.

    `events`: daftar {'time': epoch UTC, 'currency': 'USD', ...} dengan
    waktu pasti, semua dampak. `currencies`: mata uang terdampak untuk pair,
    harus diberikan secara eksplisit. Periode coverage harus mencakup dari
    T-30 menit sampai T+60 menit dibanding waktu pemeriksaan.
    """
    try:
        now, start, end = _ts(now), _ts(coverage_start), _ts(coverage_end)
        if start > now - 1800 or end < now + 3600 or end <= start:
            raise ValueError('CAKUPAN_NEWS_TIDAK_LENGKAP')
        if not isinstance(events, list) or not isinstance(currencies, (list, tuple, set)) or not currencies:
            raise ValueError('NEWS_TIDAK_VALID')
        ccys = set()
        for currency in currencies:
            if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isalpha():
                raise ValueError('MATA_UANG_TIDAK_VALID')
            ccys.add(currency.upper())
        normalized = []
        for event in events:
            if not isinstance(event, dict):
                raise ValueError('NEWS_TIDAK_VALID')
            when = _ts(event.get('time'))
            currency = event.get('currency')
            if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isalpha():
                raise ValueError('NEWS_TIDAK_VALID')
            if not start <= when <= end:
                raise ValueError('NEWS_DI_LUAR_CAKUPAN')
            if currency.upper() in ccys:
                normalized.append(when)
        block = any(t - 3600 <= now < t + 1800 for t in normalized)
        # Jika terminal reconnect setelah news, tetap minta close selama
        # periode entry diblokir; jangan menyentuh posisi di luar S4.
        close = any(t - 1800 <= now < t + 1800 for t in normalized)
        return {'allow_entry': not block, 'close_s4_affected': close,
                'reason': 'NEWS_BLOCK' if block else 'NEWS_CLEAR'}
    except (ValueError, TypeError, OverflowError):
        return {'allow_entry': False, 'close_s4_affected': False,
                'reason': 'NEWS_TIDAK_VALID_ATAU_BELUM_LENGKAP'}


def no_open_position(symbol, positions):
    """Semua posisi akun; None/format tak dikenal -> blokir.

    Pemanggil kelak wajib menyediakan daftar posisi akun yang lengkap dan
    broker-symbol yang sudah di-resolve, bukan daftar yang difilter S4.
    """
    if not isinstance(symbol, str) or not symbol or not isinstance(positions, (list, tuple)):
        return False
    for position in positions:
        if not isinstance(position, dict) or not isinstance(position.get('symbol'), str) or not position['symbol']:
            return False
        if position['symbol'].upper() == symbol.upper():
            return False
    return True
