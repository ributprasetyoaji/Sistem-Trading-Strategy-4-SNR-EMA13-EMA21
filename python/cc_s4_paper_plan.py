"""Rangkaian sinyal dan filter untuk tes paper, tanpa order/close/modify.

Bukan permission untuk trading: selalu `allow_live=False`. Data posisi harus
mencakup seluruh akun, kalender/jadwal yang valid disediakan pemanggil.
"""
import math
from cc_s4_candidate import evaluate_candidate
from cc_s4_guard_preparation import weekend_check, news_check, no_open_position
from cc_s4_money import daily_loss_hit, initial_stop_budget


def inspect_pair(*, now, symbol, pair_enabled, lot, currency, baseline_equity,
                 current_equity, positions, weekend, news, h1, m5, m1):
    def blocked(reason, news_close=False):
        return {'signal': None, 'allow_live': False, 'paper_candidate': False,
                'news_close_intent': news_close, 'reason': reason}
    if not isinstance(news, dict):
        return blocked('NEWS_BELUM_TERSEDIA')
    n = news_check(now, news.get('start'), news.get('end'),
                   news.get('events'), news.get('currencies'))
    close_intent = bool(n['close_s4_affected'])
    # Intent adalah informasi saja; integrasi harus membuktikan kepemilikan S4.
    if not n['allow_entry']:
        return blocked(n['reason'], close_intent)
    if not isinstance(pair_enabled, bool) or not pair_enabled:
        return blocked('PAIR_OFF', close_intent)
    wk = weekend_check(now, weekend)
    if not wk['allow_entry']:
        return blocked(wk['reason'], close_intent)
    try:
        if daily_loss_hit(baseline_equity, current_equity, currency):
            return blocked('DAILY_LOSS', close_intent)
        budget = initial_stop_budget(currency)
        if isinstance(lot, bool):
            raise ValueError('LOT_INVALID')
        num = float(lot)
        if not math.isfinite(num) or num <= 0:
            raise ValueError('LOT_INVALID')
    except (ValueError, TypeError, OverflowError):
        return blocked('LOT_ATAU_AKUN_TIDAK_VALID', close_intent)
    if not no_open_position(symbol, positions):
        return blocked('POSISI_SUDAH_ADA_ATAU_TIDAK_TERSEDIA', close_intent)
    candidate = evaluate_candidate(h1, m5, m1, now)
    if not candidate.get('signal'):
        return blocked(candidate['reason'], close_intent)
    return {'signal': candidate['signal'], 'signal_id': candidate['signal_id'],
            'lot_manual': num, 'stop_budget': budget,
            'paper_candidate': True, 'allow_live': False,
            'news_close_intent': close_intent,
            'reason': 'PAPER_ONLY_BELUM_TERHUBUNG_BROKER'}
