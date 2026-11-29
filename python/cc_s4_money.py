"""Perhitungan nominal S4; murni, belum terhubung order atau posisi broker.

Broker belum memvalidasi harga, komisi, tick, margin, slippage atau stop-level.
Angka nominal tidak menjamin harga eksekusi atau kerugian di pasar nyata.
"""
from decimal import Decimal, InvalidOperation, ROUND_FLOOR

RATE_IDR_PER_USD = Decimal('18000')
INITIAL_STOP_IDR = Decimal('270000')
DAILY_LOSS_IDR = Decimal('810000')


def _number(value):
    try:
        result = Decimal(str(value))
    except (ValueError, InvalidOperation):
        raise ValueError('NOMINAL_TIDAK_VALID')
    if not result.is_finite():
        raise ValueError('NOMINAL_TIDAK_VALID')
    return result


def _to_idr(value, currency):
    amount = _number(value)
    cur = str(currency or '').upper()
    if cur == 'IDR':
        return amount
    if cur == 'USD':
        return amount * RATE_IDR_PER_USD
    raise ValueError('MATA_UANG_TIDAK_DIDUKUNG')


def _from_idr(value, currency):
    cur = str(currency or '').upper()
    if cur == 'IDR':
        return value
    if cur == 'USD':
        return value / RATE_IDR_PER_USD
    raise ValueError('MATA_UANG_TIDAK_DIDUKUNG')


def initial_stop_budget(currency):
    return _from_idr(INITIAL_STOP_IDR, currency)


def daily_loss_hit(initial_equity, current_equity, currency):
    initial, current = _to_idr(initial_equity, currency), _to_idr(current_equity, currency)
    if initial <= 0 or current < 0:
        raise ValueError('EQUITY_TIDAK_VALID')
    return current <= initial - DAILY_LOSS_IDR


def trailing_target(floating_profit, currency, previous_target=None):
    """Nominal profit terkunci, bukan harga SL dan bukan perintah modify.

    Penguncian yang pernah naik tidak boleh turun saat profit kembali turun.
    None artinya belum ada target trailing.
    """
    profit = _to_idr(floating_profit, currency)
    if profit >= Decimal('270000'):
        steps = ((profit - Decimal('270000')) / Decimal('75000')).to_integral_value(rounding=ROUND_FLOOR)
        target = Decimal('200000') + steps * Decimal('75000')
    elif profit >= Decimal('150000'):
        target = Decimal('50000')
    else:
        target = None
    if previous_target is not None:
        previous = _to_idr(previous_target, currency)
        if previous < 0:
            raise ValueError('TARGET_TIDAK_VALID')
        target = previous if target is None else max(target, previous)
    return None if target is None else _from_idr(target, currency)
