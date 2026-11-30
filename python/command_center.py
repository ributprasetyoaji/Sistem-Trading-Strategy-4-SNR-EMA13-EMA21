"""Local-only, read-only MT5 monitor backend for the S4 dashboard.

All POST/PUT/DELETE/PATCH requests are rejected; this process has no trading
code. It does not control other EAs or programs running on the terminal.
"""
import json
import os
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


def make_server(monitor,port=8082):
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
                try:self.send_json(200,monitor.latest() if monitor._worker else monitor.status())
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
    server=make_server(monitor)
    monitor.start_background()
    print('S4: filter konfigurasi berjalan; strategi entry dan semua perintah order tetap OFF.',flush=True)
    print('Proses ini tidak mematikan EA atau program lain.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();monitor.close()

if __name__=='__main__':main()
