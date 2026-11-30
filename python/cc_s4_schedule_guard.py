"""Adapter jadwal manual untuk paper. Tidak terhubung ke engine atau order.

Coverage wajib dikonfirmasi eksplisit pada snapshot dan oleh pemanggil.
UI pada branch WIP menyediakan konfirmasi draft; main v4.76 belum.
Daftar kosong tidak otomatis lengkap.
"""
from datetime import datetime, timedelta, timezone
import math
from cc_s4_schedule import validate
from cc_s4_guard_preparation import news_check, weekend_check

WIB=timezone(timedelta(hours=7))


def prepare_schedule(snapshot, symbol, currencies, *, news_coverage_confirmed):
    """Ubah jadwal tersimpan menjadi input guard paper atau return None.

    Nama instrumen harus sama persis dengan simbol broker; mapping mata uang
    dan konfirmasi kalender diberikan secara eksplisit, tidak disimpulkan.
    """
    try:
        if not isinstance(snapshot,dict) or snapshot.get('error') is not False or snapshot.get('news_confirmed') is not True or news_coverage_confirmed is not True:
            return None
        if not isinstance(symbol,str) or not symbol or not isinstance(currencies,(list,tuple)) or not currencies:return None
        if any(not isinstance(x,str) or len(x)!=3 or not x.isascii() or not x.isalpha() for x in currencies):return None
        data=validate(snapshot['data']);rows=[r for r in data['weekend'] if r['symbol']==symbol]
        if len(rows)!=1:return None
        n=data['news']
        if not n['start'] or not n['end']:return None
        start=datetime.strptime(n['start'],'%Y-%m-%d').replace(tzinfo=WIB)
        end=(datetime.strptime(n['end'],'%Y-%m-%d')+timedelta(days=1)).replace(tzinfo=WIB)
        events=[]
        for ev in n['events']:
            dt=datetime.strptime(ev['date']+' '+ev['time'],'%Y-%m-%d %H:%M').replace(tzinfo=WIB)
            events.append({'time':dt.timestamp(),'currency':ev['currency']})
        return {'weekend':rows[0], 'news':{'start':start.timestamp(),'end':end.timestamp(),
                'events':events,'currencies':[x.upper() for x in currencies]},'allow_live':False}
    except (KeyError,ValueError,TypeError,OverflowError,OSError):return None


def inspect_guards(prepared, now, *, position_opened_at=None):
    if not isinstance(prepared,dict):return {'allow_entry':False,'close_s4_affected':False,'reason':'JADWAL_BELUM_TERVERIFIKASI','allow_live':False}
    try:
        if isinstance(now,bool) or not math.isfinite(float(now)) or float(now)<=0:raise ValueError('WAKTU_INVALID')
        now=float(now);n=prepared['news'];news=news_check(now,n['start'],n['end'],n['events'],n['currencies'])
        weekend=weekend_check(now,prepared['weekend'])
        # Kalender valid/terkonfirmasi: event yang diketahui masih dapat
        # memunculkan close intent meski cakupan sekitar waktu tidak lengkap.
        # Tidak ada close broker di modul paper ini.
        ccys=set(n['currencies'])
        close_known=any(e['currency'] in ccys and e['time']-1800 <= now < e['time']+1800 for e in n['events'])
        if position_opened_at is not None:
            if isinstance(position_opened_at,bool) or not math.isfinite(float(position_opened_at)) or not 0<float(position_opened_at)<=now:
                raise ValueError('WAKTU_POSISI_INVALID')
            opened=float(position_opened_at)
            # On reconnect after T+30, a position which was open during the
            # news window still needs closure. A newer position is not targeted.
            close_known = close_known or any(e['currency'] in ccys and e['time']-1800 <= now and opened < e['time']+1800 for e in n['events'])
        return {'allow_entry':news['allow_entry'] and weekend['allow_entry'],
                'close_s4_affected':close_known,
                'reason':news['reason'] if not news['allow_entry'] else weekend['reason'],
                'allow_live':False}
    except (KeyError,ValueError,TypeError):return {'allow_entry':False,'close_s4_affected':False,'reason':'JADWAL_INVALID','allow_live':False}
