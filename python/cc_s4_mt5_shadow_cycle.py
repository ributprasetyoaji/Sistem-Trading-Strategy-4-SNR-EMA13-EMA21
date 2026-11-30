"""Experimental integrated MT5 demo *shadow* cycle; no order transmission.

Combines reading complete positions, daily ledger, draft lot/calendar, S4 bars,
capacity/dedup and MT5 order_check. This is not connected to command_center and
cannot manage positions or trade. It does not solve atomic broker snapshots,
account switch races, uncertain fills, real ownership, trailing, or news close.
"""
from cc_s4_mt5_snapshot import read_demo_snapshot
from cc_s4_schedule_guard import prepare_schedule, inspect_guards
from cc_s4_paper_plan import inspect_pair, rank_paper_candidates
from cc_s4_mt5_order_dryrun import inspect_order_demo


def _journal_view(journal, account, positions):
    """Read WIP journal and compare complete positions; never reserve an order."""
    con=None
    try:
        if journal.identity[:2] != (account['server'],account['login']):
            raise ValueError('AKUN_JOURNAL_TIDAK_COCOK')
        con=journal._connect()
        if con.execute("SELECT COUNT(*) FROM actions WHERE state='PENDING'").fetchone()[0]:
            raise ValueError('MANAJEMEN_BELUM_TERREKONSILIASI')
        rows=con.execute('SELECT signal,symbol,state,ticket,position_id FROM intents').fetchall()
        observed={p['ticket']:(p['symbol'].upper(),p['magic'],p['identifier']) for p in positions}
        known=set();owned=[];used=set()
        for signal,sym,state,ticket,position_id in rows:
            if not isinstance(signal,str) or not signal or not isinstance(sym,str) or not sym or state not in ('RESERVED','ATTEMPTED','OPEN','CLOSED','REJECTED'):
                raise ValueError('JOURNAL_INVALID')
            used.add(signal)
            if state in ('RESERVED','ATTEMPTED'):raise ValueError('ORDER_BELUM_TERREKONSILIASI')
            if state=='OPEN':
                if type(ticket) is not int or observed.get(ticket)!=(sym,journal.identity[2],position_id):
                    raise ValueError('POSISI_S4_BELUM_TERREKONSILIASI')
                known.add(ticket);owned.append({'symbol':sym,'ticket':ticket})
        if any(magic==journal.identity[2] and ticket not in known for ticket,(_,magic,_) in observed.items()):
            raise ValueError('MAGIC_ATAU_POSISI_TIDAK_DIKENAL')
        return owned,used
    finally:
        if con:con.rollback();con.close()


def _rates(mt5, symbol):
    result=[]
    for name,count in (('TIMEFRAME_H1',250),('TIMEFRAME_M5',250),('TIMEFRAME_M1',160)):
        tf=getattr(mt5,name,None)
        if type(tf) is not int:raise ValueError('TIMEFRAME_MT5_TIDAK_TERSEDIA')
        raw=mt5.copy_rates_from_pos(symbol,tf,0,count)
        if raw is None:raise ValueError('DATA_MT5_TIDAK_TERSEDIA')
        fields={k:list(raw[k]) for k in ('time','open','high','low','close')}
        if not fields['time'] or any(len(x)!=len(fields['time']) for x in fields.values()):
            raise ValueError('DATA_MT5_TIDAK_VALID')
        result.append(fields)
    return result


def inspect_shadow_cycle(mt5, *, now, pairs, schedule_snapshot, lot_snapshot, ledger, journal):
    """Single read-only market/order cycle; ledger check can persist daily state.

    Pairs is a list of explicit mappings {canonical,symbol,enabled,currencies,
    cost_estimate}, costs in account currency. Does not enable orders, does not
    close/trail positions, and successful checks are not permission to trade.
    """
    out={'mode':'SHADOW_SAJA','entry_enabled':False,'order_sent':False,
         'allow_live':False,'candidates':[],'blocked':{},'error':None}
    try:
        if not isinstance(pairs,list) or not pairs or len(pairs)>100:raise ValueError('DAFTAR_PAIR_INVALID')
        if not isinstance(lot_snapshot,dict) or lot_snapshot.get('error') is not False or not isinstance(lot_snapshot.get('lots'),dict):
            raise ValueError('LOT_DRAFT_TIDAK_TERSEDIA')
        snap=read_demo_snapshot(mt5)
        if not snap['ok']:raise ValueError('SNAPSHOT_DEMO_TIDAK_TERSEDIA')
        account=snap['account'];positions=snap['positions']
        owned,used=_journal_view(journal,account,positions)
        daily=ledger.check(server=account['server'],login=account['login'],currency=account['currency'],equity=account['equity'],now=now,connected=True)
        if not daily.get('allow_entry'):raise ValueError(daily.get('reason','DAILY_INVALID'))
        decisions=[];seen=set();mapping={}
        for cfg in pairs:
            if not isinstance(cfg,dict):raise ValueError('PAIR_INVALID')
            sym=cfg.get('symbol');canonical=cfg.get('canonical')
            if not isinstance(sym,str) or not sym or not isinstance(canonical,str) or not canonical or sym.upper() in seen:
                raise ValueError('PAIR_ATAU_MAPPING_INVALID')
            seen.add(sym.upper());mapping[sym]=cfg
            prep=prepare_schedule(schedule_snapshot,sym,cfg.get('currencies'),news_coverage_confirmed=True)
            guard=inspect_guards(prep,now)
            if not guard['allow_entry']:
                out['blocked'][sym]=guard['reason'];continue
            if cfg.get('enabled') is not True:
                out['blocked'][sym]='PAIR_OFF';continue
            lot=lot_snapshot['lots'].get(canonical)
            if lot is None:
                out['blocked'][sym]='LOT_DRAFT_BELUM_DIISI';continue
            try:
                h1,m5,m1=_rates(mt5,sym)
                decision=inspect_pair(now=now,symbol=sym,pair_enabled=True,lot=lot,
                    currency=account['currency'],baseline_equity=daily['baseline'],current_equity=account['equity'],
                    positions=positions,s4_positions=owned,weekend=prep['weekend'],news=prep['news'],h1=h1,m5=m5,m1=m1)
                if not decision['paper_candidate']:
                    out['blocked'][sym]=decision['reason'];continue
                if decision['signal_id'] in used:
                    out['blocked'][sym]='SINYAL_SUDAH_DIGUNAKAN';continue
                decisions.append(decision)
            except (ValueError,TypeError,KeyError,IndexError):
                out['blocked'][sym]='DATA_PAIR_TIDAK_VALID'
        checked_candidates=[]
        for decision in decisions:
            sym=decision['symbol'];cfg=mapping[sym]
            checked=inspect_order_demo(mt5,symbol=sym,side=decision['signal'],lot=lot_snapshot['lots'][cfg['canonical']],
                                       cost_estimate=cfg.get('cost_estimate'),magic=journal.identity[2],now=now)
            if not checked['ok']:
                out['blocked'][sym]=checked['reason'];continue
            decision['_checked_sl']=checked['request_preview']['sl']
            checked_candidates.append(decision)
        for decision in rank_paper_candidates(checked_candidates,owned):
            out['candidates'].append({'symbol':decision['symbol'],'signal':decision['signal'],'signal_id':decision['signal_id'],
                                      'confirmed_at':decision['confirmed_at'],'order_check':'LULUS_TANPA_ORDER',
                                      'sl':decision['_checked_sl'],'tp':None})
        # Snapshot again and latch daily on most recent equity. This detects
        # some changes but is explicitly not atomic with broker or execution.
        last=read_demo_snapshot(mt5)
        if not last['ok'] or any(last['account'][k]!=account[k] for k in ('server','login','currency')) or last['positions']!=positions:
            raise ValueError('AKUN_ATAU_POSISI_BERUBAH')
        last_daily=ledger.check(server=account['server'],login=account['login'],currency=account['currency'],equity=last['account']['equity'],now=now,connected=True)
        if not last_daily.get('allow_entry'):raise ValueError(last_daily.get('reason','DAILY_INVALID'))
    except Exception as e:
        out['candidates']=[]
        out['error']=str(e) if isinstance(e,ValueError) else 'SIKLUS_SHADOW_GAGAL'
    return out
