"""Serve the private V3 application on this computer only, using Python inference."""
import argparse
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from assemble import private_page
from engine import load_workspace


def start(workspace, port):
    first = next(r['id'] for r in workspace.index if r['sample'] and r['split']=='test')
    page = private_page({'mode':'live','start':first,'index':workspace.index}).encode()

    class App(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def reply(self, status, kind, body):
            self.send_response(status)
            self.send_header('Content-Type',kind+'; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','private, no-store')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Cross-Origin-Resource-Policy','same-origin')
            self.send_header('Content-Security-Policy',
                "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; img-src data: blob:; frame-ancestors 'none'; "
                "base-uri 'none'; form-action 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError):
                pass

        def do_GET(self):
            if self.headers.get('Host') != '127.0.0.1:'+str(self.server.server_port):
                return self.reply(403,'text/plain',b'Use the printed local address.')
            url = urlsplit(self.path)
            if url.path in ('/','/index.html'):
                return self.reply(200,'text/html',page)
            if url.path == '/favicon.ico':
                return self.reply(204,'text/plain',b'')
            if url.path != '/case':
                return self.reply(404,'text/plain',b'Not found.')
            try:
                params = parse_qs(url.query)
                i = int(params['i'][0])
                if not 0 <= i < len(workspace.index):
                    raise ValueError()
            except (KeyError, ValueError, IndexError):
                return self.reply(400,'text/plain',b'Invalid selection.')
            try:
                record = workspace.case(workspace.index[i]['id'])
                content = json.dumps(record,allow_nan=False,separators=(',',':')).encode()
            except Exception:
                return self.reply(500,'text/plain',b'Run or consistency check failed. Verify the V3 workspace.')
            self.reply(200,'application/json',content)

    with HTTPServer(('127.0.0.1',port),App) as httpd:
        print(f'Open http://127.0.0.1:{httpd.server_port}/ on this computer. Press Ctrl+C to stop.',flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('v3',type=Path,nargs='?',default=Path(__file__).resolve().parents[1])
    cli.add_argument('--port',type=int,default=8765)
    args=cli.parse_args()
    start(load_workspace(args.v3),args.port)

