"""Kompatibilitas fail-closed: aturan filter pasar S4 telah dihapus."""
def entry_blocked(*args, **kwargs):
    return True, "STRATEGY_EMPTY", "Strategi kosong: entry nonaktif"
