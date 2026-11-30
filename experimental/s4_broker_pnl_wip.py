"""Read-only, non-authorizing S4 P&L reconciliation prototype.

NOT attached to any engine, never sends orders, and must NOT authorize entry.
Only journal-owned position IDs are queried. Real brokers may truncate history,
book commissions separately, alter ownership, or change state between reads.
A return of ``complete=False`` is intentional even after internally consistent
checks: completeness, midnight reference and broker parity remain unproven.
"""
from decimal import Decimal, InvalidOperation
import math,time


def _num(x,*,positive=False):
    if isinstance(x,bool):raise ValueError('ANGKA_INVALID')
    try:n=Decimal(str(x))
    except (InvalidOperation,ValueError,TypeError):raise ValueError('ANGKA_INVALID')
    if not n.is_finite() or (positive and n<=0):raise ValueError('ANGKA_INVALID')
    return n


def _int(x):
    if type(x) is not int or x<=0:raise ValueError('IDENTITAS_INVALID')
    return x


def _symbol(x):
    if not isinstance(x,str) or not x or len(x)>64 or not all(ch.isalnum() or ch in '._-' for ch in x):raise ValueError('SIMBOL_INVALID')
    return x.upper()


def _account(api,identity,currency):
    term=api.terminal_info();a=api.account_info()
    if term is None or getattr(term,'connected',None) is not True or a is None:raise ValueError('AKUN_TIDAK_TERSEDIA')
    if (getattr(a,'server',None),str(getattr(a,'login',None)))!=identity[:2] or getattr(a,'currency',None)!=currency:
        raise ValueError('IDENTITAS_AKUN_BERUBAH')
    if type(getattr(a,'trade_mode',None)) is not int or a.trade_mode!=getattr(api,'ACCOUNT_TRADE_MODE_DEMO',None):raise ValueError('BUKAN_AKUN_DEMO')
    return (a.server,str(a.login),a.currency,a.trade_mode,getattr(a,'margin_mode',None))


def _journal(journal):
    con=journal._connect()
    try:
        rows=con.execute('SELECT signal,symbol,state,ticket,position_id,open_volume,needs_emergency FROM intents ORDER BY signal').fetchall()
        pending=con.execute("SELECT COUNT(*) FROM actions WHERE state='PENDING'").fetchone()[0]
        if pending:raise ValueError('AKSI_BELUM_TERREKONSILIASI')
        positions={}
        for signal,symbol,state,ticket,pid,volume,emergency in rows:
            if state in ('RESERVED','ATTEMPTED'):raise ValueError('ORDER_BELUM_TERREKONSILIASI')
            if state=='REJECTED':continue
            if state not in ('OPEN','CLOSED') or emergency:raise ValueError('JOURNAL_BELUM_TERREKONSILIASI')
            _int(ticket);_int(pid);sym=_symbol(symbol);v=_num(volume,positive=True)
            if pid in positions:raise ValueError('POSISI_DUPLIKAT')
            positions[pid]=(ticket,sym,state,v)
        return positions,rows
    finally:con.rollback();con.close()


def _positions(api,owned,magic):
    raw=api.positions_get()
    if raw is None:raise ValueError('POSISI_TIDAK_TERSEDIA')
    rows={};all_ids=set()
    for p in raw:
        pid=_int(getattr(p,'identifier',None));ticket=_int(getattr(p,'ticket',None));sym=_symbol(getattr(p,'symbol',None));mg=getattr(p,'magic',None)
        if type(mg) is not int or mg<0 or pid in all_ids:raise ValueError('POSISI_INVALID')
        all_ids.add(pid)
        volume=_num(getattr(p,'volume',None),positive=True)
        if mg==magic and pid not in owned:raise ValueError('POSISI_S4_TIDAK_DIKENAL')
        if pid in owned:
            expected_ticket,expected_sym,state,initial=owned[pid]
            if mg!=magic or ticket!=expected_ticket or sym!=expected_sym or state!='OPEN' or volume>initial:raise ValueError('POSISI_S4_TIDAK_COCOK')
            ptype=getattr(p,'type',None)
            if type(ptype) is not int or ptype not in (getattr(api,'POSITION_TYPE_BUY',None),getattr(api,'POSITION_TYPE_SELL',None)):raise ValueError('TIPE_POSISI_INVALID')
            rows[pid]=(ticket,sym,volume,ptype,_num(getattr(p,'profit',None)),_num(getattr(p,'swap',None)))
    for pid,(_,_,state,_) in owned.items():
        if state=='OPEN' and pid not in rows:raise ValueError('POSISI_S4_BELUM_TERREKONSILIASI')
    return rows


def inspect_s4_pnl(api, *, journal, currency):
    """Inspect S4 journal and broker objects; returns estimates, never a permit.

    Floating includes current position profit and swap; realized includes all
    matching deal profit, commission, swap and fee, in account currency. It
    ignores manual positions and does not infer a 00.00 WIB baseline. Errors
    fail closed and never convert incomplete data to zero.
    """
    out={'ok':False,'complete':False,'order_allowed':False,'reason':'PNL_S4_BELUM_TERVERIFIKASI'}
    try:
        if currency not in ('USD','IDR'):raise ValueError('MATA_UANG_TIDAK_DIDUKUNG')
        ident=journal.identity
        if not isinstance(ident,tuple) or len(ident)!=3:raise ValueError('IDENTITAS_JOURNAL_INVALID')
        first=_account(api,ident,currency);owned,journal_rows=_journal(journal)
        names=('DEAL_TYPE_BUY','DEAL_TYPE_SELL','DEAL_ENTRY_IN','DEAL_ENTRY_OUT','POSITION_TYPE_BUY','POSITION_TYPE_SELL')
        constants=[getattr(api,n,None) for n in names]
        if any(type(v) is not int for v in constants) or any(constants[a]==constants[b] for a,b in ((0,1),(2,3),(4,5))):raise ValueError('KONSTANTA_MT5_INVALID')
        deal_to_position={constants[0]:constants[4],constants[1]:constants[5]}
        pos1=_positions(api,owned,ident[2]);realized=Decimal(0)
        for pid,(ticket,sym,state,initial_volume) in owned.items():
            deals=api.history_deals_get(position=pid)
            if deals is None or len(deals)==0:raise ValueError('HISTORY_S4_TIDAK_TERSEDIA')
            ids=set();incoming=Decimal(0);outgoing=Decimal(0);entry_type=None;entry_times=[];exit_times=[]
            for d in deals:
                deal_id=_int(getattr(d,'ticket',None));timestamp=_int(getattr(d,'time_msc',None))
                if deal_id in ids or getattr(d,'position_id',None)!=pid or _symbol(getattr(d,'symbol',None))!=sym:raise ValueError('HISTORY_S4_INVALID')
                ids.add(deal_id);direction=getattr(d,'type',None);entry=getattr(d,'entry',None)
                if type(direction) is not int or direction not in (getattr(api,'DEAL_TYPE_BUY',None),getattr(api,'DEAL_TYPE_SELL',None)):raise ValueError('TIPE_DEAL_TIDAK_DIDUKUNG')
                volume=_num(getattr(d,'volume',None),positive=True)
                if entry==getattr(api,'DEAL_ENTRY_IN',None):
                    if getattr(d,'magic',None)!=ident[2] or (entry_type is not None and entry_type!=direction):raise ValueError('ENTRY_S4_TIDAK_COCOK')
                    entry_type=direction;incoming+=volume;entry_times.append(timestamp)
                elif entry==getattr(api,'DEAL_ENTRY_OUT',None):
                    outgoing+=volume;exit_times.append((timestamp,direction))
                else:raise ValueError('TIPE_ENTRY_TIDAK_DIDUKUNG')
                realized+=sum((_num(getattr(d,key,None)) for key in ('profit','commission','swap','fee')),Decimal(0))
            if entry_type is None or incoming!=initial_volume or outgoing>incoming or (exit_times and min(t for t,_ in exit_times)<max(entry_times)):
                raise ValueError('VOLUME_ATAU_URUTAN_HISTORY_INVALID')
            if any(direction==entry_type for _,direction in exit_times):raise ValueError('ARAH_EXIT_TIDAK_COCOK')
            remaining=incoming-outgoing
            if state=='CLOSED' and remaining!=0:raise ValueError('CLOSE_BELUM_TERVERIFIKASI')
            if state=='OPEN':
                p=pos1.get(pid)
                if p is None or p[2]!=remaining or p[3]!=deal_to_position[entry_type]:raise ValueError('VOLUME_POSISI_TIDAK_COCOK')
        pos2=_positions(api,owned,ident[2]);last=_account(api,ident,currency);owned2,rows2=_journal(journal)
        if first!=last or journal_rows!=rows2 or owned!=owned2 or {k:v[:4] for k,v in pos1.items()}!={k:v[:4] for k,v in pos2.items()}:
            raise ValueError('AKUN_ATAU_POSISI_BERUBAH')
        floating=sum((p[4]+p[5] for p in pos2.values()),Decimal(0))
        out.update(ok=True,reason='PNL_S4_PERKIRAAN_BELUM_TERVERIFIKASI',identity=(ident[0],ident[1],currency,str(ident[2])),
                   timestamp=time.time(),realized=realized,floating=floating,positions=len(pos2))
    except (ValueError,TypeError,AttributeError,InvalidOperation,OverflowError) as e:
        out['reason']=str(e) if isinstance(e,ValueError) else 'PEMBACAAN_PNL_S4_GAGAL'
    except Exception:out['reason']='PEMBACAAN_PNL_S4_GAGAL'
    return out
