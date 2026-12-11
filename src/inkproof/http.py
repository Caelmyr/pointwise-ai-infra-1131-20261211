"""JSON endpoints for a desk operating on the same on-disk archive."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .dispatch import apply, route_map
from .wire import Reject, canonical, ensure


MAX_BODY = 262_144


def body_length(headers):
    ensure(headers.get_content_type() == 'application/json', 'expected an application/json object', 415)
    raw = headers.get('Content-Length', '')
    ensure(raw.isascii() and raw.isdecimal() and len(raw) <= 8, 'missing or invalid content length', 411)
    size = int(raw)
    ensure(0 < size <= MAX_BODY, 'body size outside allowed range', 413)
    return size


def create_server(book, host, port):
    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def send_json(self, code, value):
            data = canonical(value).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/healthz':
                with book.transaction(write=False) as state:
                    version = state['version']
                self.send_json(200, {'ok': True, 'book_version': version})
            elif path == '/routes':
                self.send_json(200, {'operations': route_map()})
            else:
                self.send_json(404, {'error': 'route not found'})

        def do_POST(self):
            try:
                path = urlsplit(self.path).path
                ensure(path in route_map(), 'route not found', 404)
                size = body_length(self.headers)
                body = self.rfile.read(size)
                ensure(len(body) == size, 'incomplete JSON object')
                packet = json.loads(body)
                result = apply(book, path[4:], packet)
                self.send_json(200, result)
            except Reject as exc:
                self.send_json(exc.code, {'error': str(exc)})
            except (ValueError, UnicodeError):
                self.send_json(400, {'error': 'malformed JSON'})
            except OSError:
                self.send_json(503, {'error': 'archive book unavailable'})

    return ThreadingHTTPServer((host, port), Endpoint)


def serve(book, host, port):
    with create_server(book, host, port) as server:
        print(f'inkproof ready {server.server_port}', flush=True)
        try:
            server.serve_forever(poll_interval=0.05)
        except KeyboardInterrupt:
            return
