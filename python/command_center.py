"""Local S4 status API; optional experimental demo worker, no strategy built in.

HTTP mutations remain rejected. The optional runtime can manage verified demo
positions once separately configured; it is not validated with a real broker.
"""
import json
import os
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from cc_monitor_mt5 import Monitor

MONITOR_ONLY_PROTOCOL = 'RBT_MT5_READ_ONLY_V1'


def terminal_path():
    try:
        with open('MT5_PATH.txt',encoding='utf-8-sig') as f:
            v=f.readline().strip().strip('"')
        return v if v and not v.startswith('#') else None
    except OSError:
        return None


def make_server(monitor,port=8082,runtime=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send_json(self,code,obj):
            payload=json.dumps(obj,allow_nan=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Length',str(len(payload)))
            self.end_headers();self.wfile.write(payload)
        def do_GET(self):
            u=urlsplit(self.path)
            if u.path=='/api/status':
                try:
                    status=dict(monitor.latest() if monitor._worker else monitor.status())
                    if runtime is not None:
                        rt=runtime.latest()
                        status['log']=rt.get('log',[])
                        status.update(s4_runtime=rt,s4_runtime_protocol='S4_RUNTIME_V1',monitor_only=False,
                                      strategy_empty=not rt.get('strategy_attached',False))
                        controls=dict(status.get('controls_status') or {})
                        controls.update(entry_implemented=bool(rt.get('engine_attached') and rt.get('strategy_attached')),
                                        news_close_implemented=bool(rt.get('engine_attached')),
                                        news_close_worker_active=bool(rt.get('engine_attached') and rt.get('worker_running')),
                                        news_close_broker_verified=False)
                        status['controls_status']=controls
                        status['monitor_filter_scope']='NOT_A_TRADE_AUTHORIZATION_OR_KILL_SWITCH'
                        if rt.get('engine_attached'):
                            scanner=[]
                            for row in status.get('scanner',[]):
                                item=dict(row);items=list(item.get('preliminary_blockers',[]))
                                items=[x for x in items if x!='STRATEGI_DAN_EKSEKUSI_BELUM_TERSEDIA']
                                if not rt.get('strategy_attached'):items.append('STRATEGI_BELUM_TERSEDIA')
                                item['preliminary_blockers']=items;scanner.append(item)
                            status['scanner']=scanner
                    self.send_json(200,status)
                except Exception:self.send_json(503,{'error':'Data monitor tidak tersedia'})
            elif u.path=='/api/chart':
                q=parse_qs(u.query)
                self.send_json(200,monitor.chart((q.get('sym') or [''])[0],(q.get('tf') or [''])[0],(q.get('n') or ['120'])[0]))
            else:self.send_json(404,{'error':'Tidak tersedia'})
        def reject(self):self.send_json(405,{'error':'Dashboard hanya baca; tindakan dinonaktifkan'})
        do_POST=do_PUT=do_DELETE=do_PATCH=reject
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.daemon_threads=True
    return server


def main():
    monitor=Monitor(path=terminal_path())
    # First-stage updates may not yet contain the newly allowlisted module.
    # Fall back to a monitor only; never import or launch any legacy engine.
    runtime=None
    try:
        root=str(Path(__file__).resolve().parents[1])
        if root not in sys.path:sys.path.insert(0,root)
        from experimental.connected_runtime import ConnectedRuntime
        runtime=ConnectedRuntime(monitor)
    except Exception:
        print('Runtime demo tidak tersedia; monitor tetap baca-saja.',flush=True)
    server=make_server(monitor,runtime=runtime)
    monitor.start_background()
    if runtime:runtime.start()
    print('S4: pratinjau Entry-2 hanya simulasi; belum ada strategi yang mengirim entry.',flush=True)
    print('Jika dikonfigurasi, runtime dapat menutup posisi demo S4; belum teruji broker.',flush=True)
    print('Risiko pergantian akun pada order_send belum teratasi. Program tidak mematikan EA lain.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.server_close()
        stopped=runtime.stop() if runtime else True
        if stopped:monitor.close()
        else:print('PERINGATAN: worker belum berhenti; MT5 tidak ditutup bersamaan dengan operasi.',flush=True)

if __name__=='__main__':main()
