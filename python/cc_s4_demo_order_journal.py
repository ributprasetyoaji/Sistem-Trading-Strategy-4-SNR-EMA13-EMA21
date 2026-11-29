"""EXPERIMENTAL order journal for demo-only testing; never sends an order.

Isolated preparation, not connected to MT5 or engine, never permission to trade.
The caller is responsible for trustworthy atomic broker snapshots, risk checks,
interprocess single-writer ownership, protecting the database against replacement,
and reconciliation of uncertain orders; those requirements are not solved here.
"""
import os
import re
import sqlite3

SYMBOL = re.compile(r'^[A-Za-z0-9._-]{1,64}$')
SCHEMA = 1


def _account(server, login, magic):
    if not isinstance(server, str) or not server.strip() or len(server) > 128:
        raise ValueError('SERVER_INVALID')
    if not isinstance(login, str) or not login.isdecimal() or len(login) > 24 or int(login) <= 0:
        raise ValueError('LOGIN_INVALID')
    if type(magic) is not int or not 0 < magic <= 2**31-1:
        raise ValueError('MAGIC_INVALID')
    return server.strip(), login, magic


def _symbol(symbol):
    if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol):
        raise ValueError('SYMBOL_INVALID')
    return symbol.upper()


def _snapshot(positions):
    if not isinstance(positions, (list, tuple)):
        raise ValueError('POSISI_TIDAK_TERSEDIA')
    result = {}; symbols = set()
    for p in positions:
        if not isinstance(p, dict) or type(p.get('ticket')) is not int or not 0 < p['ticket'] <= 2**63-1 or type(p.get('magic')) is not int or p['magic'] < 0:
            raise ValueError('POSISI_TIDAK_VALID')
        sym = _symbol(p.get('symbol'))
        if p['ticket'] in result:
            raise ValueError('POSISI_DUPLIKAT')
        result[p['ticket']] = (sym, p['magic']); symbols.add(sym)
    return result, symbols


class DemoJournal:
    """One account, one dedicated magic; transactions lock SQLite writers.

    Production invariants still require external controls and cannot be inferred
    from this API. Both missing and corrupt databases block; never auto-bootstrap.
    """
    def __init__(self, path, server, login, magic):
        self.path = os.path.abspath(os.fspath(path))
        self.identity = _account(server, login, magic)

    @classmethod
    def bootstrap_new(cls, path, server, login, magic):
        journal = cls(path, server, login, magic)
        os.makedirs(os.path.dirname(journal.path), exist_ok=True)
        fd = os.open(journal.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        con = sqlite3.connect(journal.path, isolation_level=None)
        try:
            con.execute('PRAGMA synchronous=FULL'); con.execute('BEGIN IMMEDIATE')
            con.execute('CREATE TABLE meta (version INTEGER NOT NULL, server TEXT NOT NULL, login TEXT NOT NULL, magic INTEGER NOT NULL)')
            con.execute('INSERT INTO meta VALUES (?,?,?,?)', (SCHEMA, *journal.identity))
            con.execute("CREATE TABLE intents (signal TEXT PRIMARY KEY, symbol TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('RESERVED','ATTEMPTED','OPEN','CLOSED','REJECTED')), ticket INTEGER UNIQUE)")
            con.commit()
        except Exception:
            con.rollback(); raise
        finally:
            con.close()
        return journal

    def _connect(self):
        if not os.path.isfile(self.path) or os.path.getsize(self.path) == 0:
            raise ValueError('JOURNAL_HILANG_ATAU_RUSAK')
        con = sqlite3.connect('file:'+self.path+'?mode=rw', uri=True, timeout=5, isolation_level=None)
        try:
            con.execute('PRAGMA synchronous=FULL'); con.execute('BEGIN IMMEDIATE')
            if con.execute('SELECT version,server,login,magic FROM meta').fetchall() != [(SCHEMA, *self.identity)]:
                raise ValueError('IDENTITAS_JOURNAL_TIDAK_COCOK')
            return con
        except Exception:
            con.close(); raise

    @staticmethod
    def _result(ok, reason):
        return {'ok': ok, 'reason': reason, 'allow_live': False, 'order_sent': False}

    def reserve(self, signal, symbol, positions):
        """Atomically reserve a signal under a complete external position snapshot.

        Reserved/attempted means unknown and blocks ALL new reservations even
        across restart until manual reconciliation. A success is NOT order permit.
        """
        con = None
        try:
            if not isinstance(signal, str) or not signal or len(signal) > 256:
                raise ValueError('SINYAL_INVALID')
            sym = _symbol(symbol); snap, symbols = _snapshot(positions)
            con = self._connect()
            rows = con.execute('SELECT signal,symbol,state,ticket FROM intents').fetchall()
            allowed_states = {'RESERVED','ATTEMPTED','OPEN','CLOSED','REJECTED'}
            for sig, old_sym, state, ticket in rows:
                if not isinstance(sig,str) or not sig or _symbol(old_sym)!=old_sym or state not in allowed_states:
                    raise ValueError('JOURNAL_INVALID')
                if state in ('RESERVED','ATTEMPTED'):
                    raise ValueError('ORDER_BELUM_TERREKONSILIASI')
                if state == 'OPEN' and (type(ticket) is not int or ticket <= 0 or snap.get(ticket) != (old_sym,self.identity[2])):
                    raise ValueError('POSISI_S4_BELUM_TERREKONSILIASI')
                if state in ('RESERVED','ATTEMPTED','REJECTED') and ticket is not None:
                    raise ValueError('JOURNAL_INVALID')
            open_tickets = {r[3] for r in rows if r[2] == 'OPEN'}
            if any(magic == self.identity[2] and ticket not in open_tickets for ticket,(_,magic) in snap.items()):
                raise ValueError('MAGIC_ATAU_POSISI_TIDAK_DIKENAL')
            if any(r[0] == signal for r in rows):
                raise ValueError('SINYAL_SUDAH_DIGUNAKAN')
            if sym in symbols:
                raise ValueError('PAIR_SUDAH_MEMILIKI_POSISI')
            if len(open_tickets) >= 2:
                raise ValueError('MAKSIMUM_DUA_POSISI')
            con.execute('INSERT INTO intents VALUES (?,?,?,NULL)', (signal, sym, 'RESERVED'))
            con.commit()
            return self._result(True, 'DRAFT_RESERVASI_SAJA')
        except (ValueError,TypeError,sqlite3.Error,OSError,OverflowError) as e:
            if con: con.rollback()
            reason = str(e) if isinstance(e, ValueError) else 'JOURNAL_INVALID'
            return self._result(False, reason)
        finally:
            if con: con.close()

    def mark_attempted(self, signal):
        """Persist BEFORE a hypothetical order. No send/retry is implemented."""
        con = None
        try:
            con=self._connect()
            cur=con.execute("UPDATE intents SET state='ATTEMPTED' WHERE signal=? AND state='RESERVED'", (signal,))
            if cur.rowcount != 1:raise ValueError('STATUS_SINYAL_INVALID')
            con.commit();return self._result(True,'ATTEMPTED_PERLU_REKONSILIASI')
        except (ValueError,TypeError,sqlite3.Error,OSError) as e:
            if con:con.rollback()
            return self._result(False,str(e) if isinstance(e,ValueError) else 'JOURNAL_INVALID')
        finally:
            if con:con.close()

    def confirm_open_fake(self, signal, ticket, positions):
        """Testing helper only; a fake snapshot is not evidence of broker fill."""
        return self.confirm_open_demo_checked(signal,ticket,positions)

    def confirm_open_demo_checked(self, signal, ticket, positions):
        """Record matching ticket after caller independently verifies demo deal/SL.

        This local journal method by itself does NOT verify a real broker fill.
        """
        con = None
        try:
            snap,_ = _snapshot(positions)
            if type(ticket) is not int or ticket <= 0:raise ValueError('TICKET_INVALID')
            con=self._connect()
            row=con.execute('SELECT symbol,state FROM intents WHERE signal=?',(signal,)).fetchone()
            if row is None or row[1]!='ATTEMPTED' or snap.get(ticket)!=(row[0],self.identity[2]):
                raise ValueError('BUKTI_FAKE_TIDAK_COCOK')
            con.execute("UPDATE intents SET state='OPEN',ticket=? WHERE signal=?",(ticket,signal))
            con.commit();return self._result(True,'OPEN_FAKE_SAJA')
        except (ValueError,TypeError,sqlite3.Error,OSError,OverflowError) as e:
            if con:con.rollback()
            return self._result(False,str(e) if isinstance(e,ValueError) else 'JOURNAL_INVALID')
        finally:
            if con:con.close()

    def confirm_closed_fake(self, signal, positions):
        """FAKE ONLY: record that a previously journaled fake ticket is absent.

        Not sufficient evidence for a real broker close. No recovery from
        attempted/unknown orders is performed here.
        """
        con=None
        try:
            snap,_=_snapshot(positions);con=self._connect()
            row=con.execute('SELECT state,ticket FROM intents WHERE signal=?',(signal,)).fetchone()
            if row is None or row[0]!='OPEN' or type(row[1]) is not int or row[1] in snap:
                raise ValueError('PENUTUPAN_FAKE_TIDAK_TERVERIFIKASI')
            con.execute("UPDATE intents SET state='CLOSED' WHERE signal=?",(signal,))
            con.commit();return self._result(True,'CLOSED_FAKE_SAJA')
        except (ValueError,TypeError,sqlite3.Error,OSError,OverflowError) as e:
            if con:con.rollback()
            return self._result(False,str(e) if isinstance(e,ValueError) else 'JOURNAL_INVALID')
        finally:
            if con:con.close()
