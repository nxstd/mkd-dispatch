"""Local, single-user demonstration. No network services are required."""
from argparse import ArgumentParser
from contextlib import closing
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sqlite3
import subprocess
import webbrowser

from bridge import ROOT, compile_java
from service import change, connect, initialize, state

FILES = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
         '/style.css': ('style.css', 'text/css')}


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, mime='application/json', code=200):
        if mime == 'application/json':
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def api(self, data=None):
        try:
            with closing(connect(self.server.database)) as db:
                if data is None:
                    db.execute('BEGIN')
                    self.reply(state(db))
                else:
                    self.reply(change(db, data))
        except ValueError as exc:
            self.reply({'error': str(exc)}, code=400)
        except (sqlite3.Error, RuntimeError, subprocess.SubprocessError, OSError) as exc:
            self.log_error('%s', exc)
            self.reply({'error': 'Ошибка БД или расчёта. См. журнал сервера.'}, code=500)

    def do_GET(self):
        if self.path == '/api':
            self.api()
        elif self.path == '/favicon.ico':
            self.send_response(204)
            self.end_headers()
        elif self.path in FILES:
            file, mime = FILES[self.path]
            self.reply((ROOT / 'web' / file).read_bytes(), mime)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != '/api':
            return self.send_error(404)
        if (self.headers.get_content_type() != 'application/json'
                or self.headers.get('Host') != self.server.authority
                or self.headers.get('Origin', self.server.url) != self.server.url):
            return self.send_error(403)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 4096:
                raise ValueError('Неверный размер запроса')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Ожидается объект JSON')
        except ValueError as exc:
            return self.reply({'error': str(exc)}, code=400)
        self.api(data)


def main():
    parser = ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--db', type=Path)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    compile_java()
    path = args.db or ROOT / 'data' / datetime.now().strftime('shift-%Y%m%d-%H%M%S-%f.sqlite')
    path.parent.mkdir(exist_ok=True, parents=True)
    with closing(connect(path)) as db:
        initialize(db)
        state(db)
    with HTTPServer(('127.0.0.1', args.port), Handler) as server:
        server.database = path
        server.authority = f'127.0.0.1:{server.server_port}'
        server.url = 'http://' + server.authority
        print(f'{server.url}   {path}   Ctrl+C', flush=True)
        if not args.no_browser:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print('Смена сохранена.')


if __name__ == '__main__':
    main()
