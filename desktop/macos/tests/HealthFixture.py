"""Synthetic loopback worker. Only the test harness uses developer tools Python."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sys
import time


mode = sys.argv[1]


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/redirected':
            Path(__file__).with_name('followed').touch()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
            return
        if self.path != '/health':
            self.send_error(404)
            return
        if mode == 'slow':
            time.sleep(2)
        if mode == 'late':
            Path(__file__).with_name('pending').touch()
            time.sleep(0.3)
        self.send_response({'redirect': 302, 'error': 503}.get(mode, 200))
        if mode == 'redirect':
            self.send_header('Location', '/redirected')
        self.end_headers()
        bodies = {'bad': b'{"status":"bad"}', 'malformed': b'{'}
        self.wfile.write(bodies.get(mode, b'{"status":"ok"}'))


with HTTPServer(('127.0.0.1', 0), Health) as server:
    print('READY ', end='', flush=True)
    time.sleep(0.05)
    print(f'http://127.0.0.1:{server.server_port}', flush=True)
    if mode != 'absent':
        server.timeout = 3
        server.handle_request()
        if mode == 'redirect':
            # Offer a successful second response so following the redirect
            # cannot look like rejection because the listener went away.
            server.timeout = 1.1
            server.handle_request()
    if mode == 'crash':
        time.sleep(0.35)
        sys.exit(1)
sys.stdin.read()
time.sleep(0.25)
