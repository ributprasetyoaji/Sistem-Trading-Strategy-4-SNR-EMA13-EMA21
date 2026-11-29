"""Read-only MT5 demo diagnostic. NEVER sends or modifies orders.

Standalone: python cc_s4_mt5_demo_preflight.py XAUUSD 0.01
Uses the current local terminal; no login/password arguments and no fallback to SIM.
NOT an activation switch; passing checks does not imply S4 is ready to trade.
"""
import argparse
import json
import math
import time
from decimal import Decimal, InvalidOperation


def _number(value, *, positive=False, nonnegative=False):
    if isinstance(value, bool):
        raise ValueError('invalid number')
    number = Decimal(str(value))
    if not number.is_finite() or (positive and number <= 0) or (nonnegative and number < 0):
        raise ValueError('invalid number')
    return number


def _strict_true(value):
    return value is True or (type(value) is int and value == 1)


def inspect_mt5(mt5, symbol, lot, now=None, max_tick_age=15):
    """Read current terminal state. MT5 argument is injected to allow fake tests.

    No login, no trades, no file changes, no changes to terminal settings. API
    exception/missing data -> blocked. Account identity is never returned.
    """
    result = {'entry_enabled': False, 'ready_to_trade': False,
              'reason': 'STRATEGI_DAN_EKSEKUSI_DEMO_BELUM_TERHUBUNG',
              'account_checks': {}, 'symbol_checks': {}, 'warnings': [
                  'Pemeriksaan ini hanya membaca; bukan izin entry.',
                  'News, weekend, daily loss, ownership, SL dan trailing belum teruji pada akun demo.']}
    account = result['account_checks']; checks = result['symbol_checks']
    def fail(key, message):
        account[key] = {'ok': False, 'detail': message}
    try:
        terminal = mt5.terminal_info()
        a = mt5.account_info()
        if terminal is None or a is None:
            fail('connection', 'Terminal atau akun MT5 tidak tersedia')
            return result
        account['connection'] = {'ok': _strict_true(getattr(terminal, 'connected', None))}
        demo = getattr(mt5, 'ACCOUNT_TRADE_MODE_DEMO', None)
        mode = getattr(a, 'trade_mode', None)
        account['demo_only'] = {'ok': type(demo) is int and type(mode) is int and mode == demo}
        hedge = getattr(mt5, 'ACCOUNT_MARGIN_MODE_RETAIL_HEDGING', None)
        margin_mode = getattr(a, 'margin_mode', None)
        account['hedging'] = {'ok': type(hedge) is int and type(margin_mode) is int and margin_mode == hedge}
        account['terminal_trading'] = {'ok': _strict_true(getattr(terminal, 'trade_allowed', None)) and getattr(terminal, 'tradeapi_disabled', None) in (False, 0) and type(getattr(terminal, 'tradeapi_disabled', None)) in (bool, int)}
        account['account_trading'] = {'ok': _strict_true(getattr(a, 'trade_allowed', None)) and _strict_true(getattr(a, 'trade_expert', None))}
        account['currency'] = {'ok': getattr(a, 'currency', None) in ('IDR', 'USD'), 'value': getattr(a, 'currency', None)}
        try:
            equity = _number(getattr(a, 'equity', None), positive=True)
            account['equity'] = {'ok': True, 'value': str(equity)}
        except (InvalidOperation, ValueError, TypeError):
            account['equity'] = {'ok': False, 'detail': 'Equity tidak tersedia atau tidak positif'}
        positions = mt5.positions_get()
        account['positions_snapshot'] = {'ok': positions is not None}
        if not isinstance(symbol, str) or not symbol or len(symbol) > 128:
            checks['symbol'] = {'ok': False, 'detail': 'Nama simbol tidak valid'}
            return result
        si = mt5.symbol_info(symbol)
        tick = mt5.symbol_info_tick(symbol)
        if si is None or tick is None:
            checks['symbol'] = {'ok': False, 'detail': 'Simbol atau harga MT5 tidak tersedia'}
            return result
        checks['symbol'] = {'ok': True, 'name': symbol}
        full = getattr(mt5, 'SYMBOL_TRADE_MODE_FULL', None)
        trade_mode = getattr(si, 'trade_mode', None)
        checks['trade_mode_full'] = {'ok': type(full) is int and type(trade_mode) is int and trade_mode == full}
        try:
            volume = _number(lot, positive=True)
            lo = _number(getattr(si, 'volume_min', None), positive=True)
            hi = _number(getattr(si, 'volume_max', None), positive=True)
            step = _number(getattr(si, 'volume_step', None), positive=True)
            ok = lo <= volume <= hi and (volume - lo) % step == 0
            checks['volume'] = {'ok': ok, 'requested': str(volume), 'min': str(lo), 'max': str(hi), 'step': str(step)}
        except (InvalidOperation, ValueError, TypeError, ArithmeticError):
            checks['volume'] = {'ok': False, 'detail': 'Lot atau spesifikasi volume tidak valid'}
        try:
            bid = _number(getattr(tick, 'bid', None), positive=True)
            ask = _number(getattr(tick, 'ask', None), positive=True)
            timestamp = _number(getattr(tick, 'time', None), positive=True)
            current = _number(time.time() if now is None else now, positive=True)
            age_limit = _number(max_tick_age, positive=True)
            age = current - timestamp
            checks['quote'] = {'ok': bid <= ask and Decimal('-2') <= age <= age_limit,
                               'bid': str(bid), 'ask': str(ask), 'age_seconds': str(age)}
        except (InvalidOperation, ValueError, TypeError, ArithmeticError):
            checks['quote'] = {'ok': False, 'detail': 'Harga atau waktu tick tidak valid'}
        try:
            size = _number(getattr(si, 'trade_tick_size', None), positive=True)
            value_loss = _number(getattr(si, 'trade_tick_value_loss', None), positive=True)
            point = _number(getattr(si, 'point', None), positive=True)
            stops = _number(getattr(si, 'trade_stops_level', None), nonnegative=True)
            freeze = _number(getattr(si, 'trade_freeze_level', None), nonnegative=True)
            checks['stop_spec'] = {'ok': True, 'tick_size': str(size), 'tick_value_loss': str(value_loss),
                                   'point': str(point), 'stops_level': str(stops), 'freeze_level': str(freeze)}
        except (InvalidOperation, ValueError, TypeError, ArithmeticError):
            checks['stop_spec'] = {'ok': False, 'detail': 'Spesifikasi SL broker tidak lengkap'}
    except Exception:
        fail('mt5_api', 'Gagal membaca data MT5; periksa koneksi dan terminal')
    return result


def inspect_demo_signal(mt5, symbol, lot, now=None):
    """Evaluasi indikator dari data MT5 demo secara shadow, tanpa order.

    Tidak menguji jadwal, risk ledger, ownership atau entry di broker.
    Membaca timeframe langsung dan mengabaikan candle yang belum tertutup
    di evaluator. Tidak mengaktifkan pair ataupun memodifikasi terminal.
    """
    from cc_s4_candidate import evaluate_candidate
    stamp = time.time() if now is None else now
    preflight = inspect_mt5(mt5, symbol, lot, now=stamp)
    result = {'entry_enabled': False, 'allow_live': False,
              'mode': 'SHADOW_BACA_SAJA', 'preflight': preflight,
              'signal': None, 'reason': 'PRECHECK_MT5_TIDAK_LULUS'}
    required = ('connection','demo_only','hedging','terminal_trading',
                'account_trading','currency','equity','positions_snapshot')
    symbol_required = ('symbol','trade_mode_full','volume','quote','stop_spec')
    if not all(preflight['account_checks'].get(k, {}).get('ok') is True for k in required):
        return result
    if not all(preflight['symbol_checks'].get(k, {}).get('ok') is True for k in symbol_required):
        return result
    try:
        rates = []
        for name, count in (('TIMEFRAME_H1', 250), ('TIMEFRAME_M5', 250), ('TIMEFRAME_M1', 160)):
            timeframe = getattr(mt5, name, None)
            if type(timeframe) is not int:
                raise ValueError('TIMEFRAME_TIDAK_TERSEDIA')
            raw = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
            if raw is None:
                raise ValueError('DATA_MT5_TIDAK_TERSEDIA')
            # Named numpy arrays pada MT5 atau dict daftar dalam tes.
            rows = {field: list(raw[field]) for field in ('time','open','high','low','close')}
            if not rows['time'] or any(len(v) != len(rows['time']) for v in rows.values()):
                raise ValueError('DATA_MT5_TIDAK_VALID')
            rates.append(rows)
        candidate = evaluate_candidate(*rates, stamp)
        result.update(signal=candidate.get('signal'), reason=candidate.get('reason'),
                      signal_id=candidate.get('signal_id'))
    except Exception:
        result['reason'] = 'DATA_MT5_TIDAK_TERSEDIA_ATAU_TIDAK_VALID'
    return result


def main():
    parser = argparse.ArgumentParser(description='Pemeriksaan lokal MT5 DEMO hanya baca; tidak menyalakan entry.')
    parser.add_argument('symbol', help='Nama simbol persis di MT5, contoh XAUUSD atau USTEC')
    parser.add_argument('lot', help='Lot manual yang ingin dicek, contoh 0.01')
    parser.add_argument('--paper-signal', action='store_true', help='Baca candle MT5 untuk evaluasi sinyal indikatif; tetap tidak mengirim order')
    args = parser.parse_args()
    try:
        import MetaTrader5 as mt5
    except ImportError:
        print(json.dumps({'entry_enabled': False, 'error': 'Paket MetaTrader5 tidak tersedia; jalankan pada Windows dengan MT5.'}))
        return 2
    if not mt5.initialize():
        print(json.dumps({'entry_enabled': False, 'error': 'MT5 tidak dapat dihubungkan; buka terminal demo terlebih dahulu.'}))
        return 2
    try:
        result = inspect_demo_signal(mt5, args.symbol, args.lot) if args.paper_signal else inspect_mt5(mt5, args.symbol, args.lot)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        # Status program tetap nonzero: seluruh pengecekan baca bisa lulus,
        # tetapi itu bukan tanda mesin entry sudah siap.
        return 1
    finally:
        mt5.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
