# -*- coding: utf-8 -*-
"""Backtest S4 dinonaktifkan: strategi lama telah dihapus di v4.53.
Riwayat kode lama tersedia pada commit 7f6a9b4. Data cache tidak dihapus.
"""

def replay_pair(*args, **kwargs):
    raise RuntimeError("Backtest S4 nonaktif: menunggu strategi baru")


def run(*args, **kwargs):
    raise RuntimeError("Backtest S4 nonaktif: menunggu strategi baru")


if __name__ == "__main__":
    raise SystemExit("Backtest S4 nonaktif: menunggu strategi baru")
