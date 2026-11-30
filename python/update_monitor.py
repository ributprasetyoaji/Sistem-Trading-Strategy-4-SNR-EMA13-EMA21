"""Optional updater: copies allowlisted monitor and isolated diagnostics, not data or BATs."""
import io
import os
from pathlib import Path
import tempfile
import urllib.request
import zipfile

URL='https://codeload.github.com/ributprasetyoaji/Sistem-Trading-Strategy-4-SNR-EMA13-EMA21/zip/refs/heads/main'
ROOT=Path(__file__).resolve().parent.parent
PROGRAM_FILES=('command_center.py','cc_monitor_mt5.py','cc_qtdashboard.py','update_monitor.py',
    'backtest4.py','cc_broker.py','cc_config.py','cc_dashboard.py','cc_risk.py','cc_s4_blueprint.py',
    'cc_s4_schedule.py','cc_scanner.py','cc_selfupdate.py','cc_strategy3.py','cc_telegram_s4.py',
    'cc_tkdashboard.py','github_hist.py','market_guard.py')
EXPERIMENTAL_FILES=('README.md','paper_engine.py','mt5_readiness_diagnostic.py',
    'MT5_ENGINE_WIP.md','demo_order_journal.py','mt5_demo_engine.py','connected_runtime.py',
    'entry2_rules.py','entry2_daily_ledger.py','entry2_stop_planner.py','ENTRY2_SIMULASI_WIP.md')
ALLOWED={'python/'+p for p in PROGRAM_FILES}|{'experimental/'+p for p in EXPERIMENTAL_FILES}|{'requirements.txt'}
MAX_ZIP=20*1024*1024


def token(root):
    t=os.environ.get('RBT_GH_TOKEN','').strip()
    if t:return t
    try:return (Path(root)/'TOKEN.txt').read_text(encoding='utf-8-sig').strip()
    except OSError:return ''


def install_zip(content,root=ROOT):
    """Validate all files first; update only explicit program paths, best-effort rollback."""
    if len(content)>MAX_ZIP:raise ValueError('ZIP terlalu besar')
    root=Path(root).resolve();data={}
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        for info in z.infolist():
            if info.is_dir():continue
            name=info.filename
            if '\\' in name or ':' in name or name.startswith('/') or any(x in ('','..','.') for x in name.split('/')):
                raise ValueError('Path ZIP tidak valid')
            parts=name.split('/')
            if len(parts)<2:continue
            rel='/'.join(parts[1:])
            if rel not in ALLOWED:continue
            if rel in data or info.file_size>2*1024*1024:raise ValueError('File ZIP tidak valid')
            if (info.external_attr >> 16) & 0o170000 == 0o120000:raise ValueError('Symlink ditolak')
            data[rel]=z.read(info)
    if set(data)!=ALLOWED or b'monitor_only' not in data['python/cc_monitor_mt5.py'] or b'do_POST=do_PUT=do_DELETE=do_PATCH=reject' not in data['python/command_center.py']:
        raise ValueError('Paket bukan versi monitor lengkap; tidak diperbarui')
    old={};written=[]
    try:
        # Only this known program directory may be created; never follow a link.
        experimental=root/'experimental'
        if experimental.is_symlink():raise ValueError('Path lokal tidak aman')
        experimental.mkdir(exist_ok=True)
        if not experimental.is_dir():raise ValueError('Path lokal tidak aman')
        for rel in sorted(data):
            target=root.joinpath(*rel.split('/'))
            if target.is_symlink() or target.parent.is_symlink() or not target.parent.is_dir():raise ValueError('Path lokal tidak aman')
            old[rel]=target.read_bytes() if target.exists() else None
            fd,tmp=tempfile.mkstemp(prefix='.monitor-',dir=str(target.parent))
            try:
                with os.fdopen(fd,'wb') as f:f.write(data[rel])
                os.replace(tmp,target)
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
            written.append(rel)
    except Exception:
        for rel in reversed(written):
            target=root.joinpath(*rel.split('/'))
            try:
                if old[rel] is None:target.unlink(missing_ok=True)
                else:target.write_bytes(old[rel])
            except OSError:pass
        raise
    return len(written)


def main():
    try:
        request=urllib.request.Request(URL,headers={'User-Agent':'RBT-Monitor-Updater'})
        t=token(ROOT)
        if t:request.add_header('Authorization','Bearer '+t)
        with urllib.request.urlopen(request,timeout=20) as response:
            content=response.read(MAX_ZIP+1)
        count=install_zip(content)
        print('Monitor diperbarui (%d file). BAT dan data lokal tidak diubah.' % count)
    except Exception:
        print('Update tidak tersedia/gagal; gunakan versi lokal monitor. Tidak ada data lokal dihapus.')

if __name__=='__main__':main()
