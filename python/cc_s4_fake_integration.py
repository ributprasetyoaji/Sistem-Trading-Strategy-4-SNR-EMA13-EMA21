"""Integrasi murni khusus fake broker berisi memori; BELUM TERHUBUNG ENGINE.

Tidak menerima adapter MT4/MT5, tidak mengirim order, tidak menyentuh akun.
Eksperimen ini tidak memenuhi syarat live: sinkronisasi hanya satu proses,
kepemilikan/eksekusi/SL belum terbukti broker, dan state fake tak persisten.
"""
import copy
import threading
from cc_s4_guard_preparation import no_open_position
from cc_s4_schedule_guard import prepare_schedule, inspect_guards
from cc_s4_paper_plan import inspect_pair, rank_paper_candidates
from cc_s4_stop_planning import initial_sl_plan, trailing_sl_plan

OWNER='S4_FAKE_ONLY'


class FakeBroker:
    def __init__(self,server='Demo',login='123',currency='IDR'):
        self.account=(server,login,currency)
        self._positions=[];self._used=set();self._next=1
        self.lock=threading.RLock();self.snapshot_available=True
    def positions(self):
        if not self.snapshot_available:return None
        return copy.deepcopy(self._positions)
    def seed_other(self,symbol):
        with self.lock:
            self._positions.append({'ticket':self._next,'symbol':symbol,'owner':'MANUAL_FAKE'})
            self._next+=1
    def _open(self,symbol,side,signal_id,sl,lot,entry):
        if signal_id in self._used:raise ValueError('DUPLIKAT')
        self._used.add(signal_id)
        position={'ticket':self._next,'symbol':symbol,'owner':OWNER,'side':side,
                  'signal_id':signal_id,'sl':sl,'tp':None,'lot':lot,'entry':entry,'lock_target':None}
        self._next+=1;self._positions.append(position);return copy.deepcopy(position)
    def _modify_stop(self,ticket,stop,target):
        for p in self._positions:
            if p.get('ticket')!=ticket or p.get('owner')!=OWNER:continue
            if p['side']=='BUY' and stop<=p['sl']:return False
            if p['side']=='SELL' and stop>=p['sl']:return False
            p['sl']=stop;p['lock_target']=target
            return True
        return False
    def _news_close(self,ticket):
        for p in list(self._positions):
            if p.get('ticket')==ticket and p.get('owner')==OWNER:
                self._positions.remove(p);return True
        return False


class FakeSession:
    def __init__(self,broker,ledger):
        if type(broker) is not FakeBroker:raise TypeError('HANYA_FAKE_BROKER')
        self.broker=broker;self.ledger=ledger

    def cycle_from_drafts(self, *, lot_snapshot, pairs, **kwargs):
        """Uji alur data draft -> fake; lot tetap divalidasi terhadap spec palsu.

        Mapping canonical -> symbol broker diberikan secara eksplisit. Hanya
        membaca snapshot; bukan persetujuan trading atau validasi broker nyata.
        """
        result={'opened':[],'news_closed':[],'trailed':[],'blocked':{},'allow_live':False}
        if not isinstance(lot_snapshot,dict) or lot_snapshot.get('error') is not False or not isinstance(lot_snapshot.get('lots'),dict) or not isinstance(pairs,dict):
            result['error']='DRAFT_LOT_TIDAK_VALID';return result
        mapped=copy.deepcopy(pairs)
        for broker_symbol,settings in mapped.items():
            if not isinstance(settings,dict):continue
            canonical=settings.pop('canonical',None)
            settings['lot']=lot_snapshot['lots'].get(canonical) if isinstance(canonical,str) else None
        return self.cycle(pairs=mapped,**kwargs)

    def cycle(self, *, now, server, login, currency, equity, connected,
              schedule, news_coverage_confirmed, pairs):
        """Paper cycle dalam lock fake. Tidak memicu transaksi di luar memori."""
        result={'opened':[],'news_closed':[],'trailed':[],'management_errors':{},'blocked':{},'allow_live':False}
        if connected is not True or not isinstance(pairs,dict) or (server,login,currency)!=self.broker.account:
            result['error']='KONEKSI_ATAU_AKUN_ATAU_PAIR_INVALID';return result
        with self.broker.lock:
            positions=self.broker.positions()
            if positions is None:
                result['error']='POSISI_TIDAK_LENGKAP';return result
            prepared={}
            for sym,settings in pairs.items():
                if isinstance(settings,dict):
                    prepared[sym]=prepare_schedule(schedule,sym,settings.get('currencies'),
                                                    news_coverage_confirmed=news_coverage_confirmed)
            # News close berdiri sendiri; hanya posisi yang berlabel fake S4.
            for p in positions:
                if p.get('owner')!=OWNER:continue
                g=inspect_guards(prepared.get(p.get('symbol')),now)
                if g['close_s4_affected'] and self.broker._news_close(p['ticket']):
                    result['news_closed'].append(p['ticket'])
            # Trailing fake tetap dikelola walaupun pair OFF / daily latch.
            for p in self.broker.positions():
                if p.get('owner')!=OWNER:continue
                settings=pairs.get(p['symbol'])
                if not isinstance(settings,dict) or 'floating_profit' not in settings:continue
                try:
                    plan=trailing_sl_plan(currency=currency,side=p['side'],lot=p['lot'],
                        **settings['spec'],entry=p['entry'],existing_sl=p['sl'],
                        floating_profit=settings['floating_profit'],previous_target=p['lock_target'])
                    if not plan['ok']:
                        result['management_errors'][p['ticket']]=plan['reason'];continue
                    if plan['modify'] and self.broker._modify_stop(p['ticket'],plan['sl'],plan['target']):
                        result['trailed'].append(p['ticket'])
                except (TypeError,KeyError,ValueError):result['management_errors'][p['ticket']]='INPUT_TIDAK_VALID'
            daily=self.ledger.check(server=server,login=login,currency=currency,equity=equity,now=now,connected=True)
            result['daily']=daily
            if not daily['allow_entry']:
                result['error']=daily['reason'];return result
            positions=self.broker.positions();owned=[p for p in positions if p.get('owner')==OWNER]
            candidates=[]
            for sym,settings in pairs.items():
                prep=prepared.get(sym);guards=inspect_guards(prep,now)
                if not guards['allow_entry']:
                    result['blocked'][sym]=guards['reason'];continue
                try:
                    decision=inspect_pair(now=now,symbol=sym,pair_enabled=settings.get('pair_enabled'),
                        lot=settings.get('lot'),currency=currency,baseline_equity=daily['baseline'],
                        current_equity=equity,positions=positions,s4_positions=owned,
                        weekend=prep['weekend'],news=prep['news'],h1=settings['h1'],m5=settings['m5'],m1=settings['m1'])
                    if not decision['paper_candidate']:
                        result['blocked'][sym]=decision['reason'];continue
                    if decision['signal_id'] in self.broker._used:
                        result['blocked'][sym]='SINYAL_SUDAH_DIGUNAKAN';continue
                    stop=initial_sl_plan(currency=currency,side=decision['signal'],lot=settings['lot'],**settings['spec'])
                    if not stop['ok']:
                        result['blocked'][sym]=stop['reason'];continue
                    decision['_stop']=stop;candidates.append(decision)
                except (TypeError,KeyError,ValueError):result['blocked'][sym]='INPUT_TIDAK_VALID'
            ranked=rank_paper_candidates(candidates,owned)
            for c in ranked:
                # Kedua pengecekan hanya atomic dalam proses fake. Bukan solusi broker live.
                positions=self.broker.positions()
                if positions is None:
                    result['error']='POSISI_TIDAK_LENGKAP';break
                owned=[p for p in positions if p.get('owner')==OWNER]
                if len(owned)>=2 or not no_open_position(c['symbol'],positions):
                    result['blocked'][c['symbol']]='KAPASITAS_ATAU_PAIR_BERUBAH';continue
                p=self.broker._open(c['symbol'],c['signal'],c['signal_id'],c['_stop']['sl'],c['lot_manual'],c['_stop']['entry_quote'])
                result['opened'].append(p)
            return result
