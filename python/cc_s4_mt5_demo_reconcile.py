"""Conservative experimental reconciliation of MT5 demo broker-closed S4.

Read-only on MT5; updates local journal only after matching entry and full close
history. Disabled by default. NOT connected to released command center. Broker
history availability/format and terminal account switch races are not proven.
"""
from decimal import Decimal
from cc_s4_mt5_snapshot import read_demo_snapshot


def _volume(v):
    if isinstance(v,bool):raise ValueError('VOLUME_INVALID')
    n=Decimal(str(v))
    if not n.is_finite() or n<=0:raise ValueError('VOLUME_INVALID')
    return n


def reconcile_missing_demo(mt5, *, journal, enabled=False):
    result={'ok':False,'closed':[],'blocked':{},'allow_live':False,'reason':'REKONSILIASI_NONAKTIF'}
    if enabled is not True:return result
    con=None
    try:
        snap=read_demo_snapshot(mt5)
        if not snap['ok'] or journal.identity[:2]!=(snap['account']['server'],snap['account']['login']):raise ValueError('AKUN_DEMO_TIDAK_TERVERIFIKASI')
        con=journal._connect()
        rows=con.execute("SELECT signal,symbol,ticket,position_id,open_volume FROM intents WHERE state='OPEN' ORDER BY ticket").fetchall()
        pending={t for (t,) in con.execute("SELECT ticket FROM actions WHERE state='PENDING'").fetchall()}
        con.rollback();con.close();con=None
        visible={p['ticket'] for p in snap['positions']}
        for signal,sym,ticket,position_id,stored_volume in rows:
            if ticket in visible:continue
            try:
                if type(ticket) is not int or type(position_id) is not int or position_id<=0:
                    raise ValueError('IDENTITAS_POSISI_INVALID')
                if ticket in pending:raise ValueError('AKSI_TICKET_BELUM_TERREKONSILIASI')
                raw=mt5.positions_get()
                if raw is None or any(type(getattr(p,'identifier',None)) is not int for p in raw):raise ValueError('IDENTIFIER_POSISI_TIDAK_TERSEDIA')
                if any(p.identifier==position_id for p in raw):raise ValueError('POSISI_MASIH_ADA')
                opened=_volume(stored_volume)
                in_code=getattr(mt5,'DEAL_ENTRY_IN',None);out_code=getattr(mt5,'DEAL_ENTRY_OUT',None)
                if type(in_code) is not int or type(out_code) is not int or in_code==out_code:raise ValueError('KONSTANTA_HISTORY_INVALID')
                history=mt5.history_deals_get(position=position_id)
                if history is None or not history:raise ValueError('HISTORY_TIDAK_TERSEDIA')
                entries=[];exits=[];ids=set()
                for deal in history:
                    ident=getattr(deal,'ticket',None);ts=getattr(deal,'time_msc',None);entry=getattr(deal,'entry',None)
                    if type(ident) is not int or ident<=0 or ident in ids or type(ts) is not int or ts<=0 or type(entry) is not int:
                        raise ValueError('HISTORY_INVALID')
                    ids.add(ident)
                    if getattr(deal,'position_id',None)!=position_id or getattr(deal,'symbol',None).upper()!=sym:
                        raise ValueError('HISTORY_TIDAK_COCOK')
                    v=_volume(getattr(deal,'volume',None))
                    if entry==in_code:
                        if getattr(deal,'magic',None)!=journal.identity[2]:raise ValueError('MAGIC_ENTRY_TIDAK_COCOK')
                        entries.append((ts,v))
                    elif entry==out_code:exits.append((ts,v))
                    else:raise ValueError('TIPE_HISTORY_TIDAK_DIDUKUNG')
                if len(entries)!=1 or not exits or entries[0][1]!=opened or any(t<entries[0][0] for t,_ in exits) or sum((v for _,v in exits),Decimal(0))!=opened:
                    raise ValueError('VOLUME_CLOSE_TIDAK_LENGKAP')
                last=read_demo_snapshot(mt5)
                if not last['ok'] or any(last['account'][k]!=snap['account'][k] for k in ('server','login','currency')) or any(p['ticket']==ticket for p in last['positions']):
                    raise ValueError('AKUN_ATAU_POSISI_BERUBAH')
                verified=journal.confirm_closed_demo_checked(signal,ticket,last['positions'])
                if not verified['ok']:raise ValueError(verified['reason'])
                result['closed'].append(ticket)
            except Exception as e:
                result['blocked'][str(ticket)]=str(e) if isinstance(e,ValueError) else 'HISTORY_TIDAK_VALID'
        result['ok']=not result['blocked']
        result['reason']='HISTORY_DICOCOKKAN_TERBATAS' if result['ok'] else 'REKONSILIASI_BELUM_SELESAI'
    except Exception as e:
        result['reason']=str(e) if isinstance(e,ValueError) else 'REKONSILIASI_GAGAL'
    finally:
        if con:con.rollback();con.close()
    return result
