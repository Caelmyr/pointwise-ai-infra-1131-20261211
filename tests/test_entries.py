import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

from inkproof.http import create_server
from support import ReviewCase


SOURCE = Path(__file__).resolve().parents[1] / 'src'


class TestEntry(ReviewCase):
    def test_one_socket_can_resume_order_started_by_cli(self):
        self.use_file()
        self.sealed()
        self.approve()
        self.prepare()
        argv = [sys.executable, '-m', 'inkproof', '--book', str(self.file), 'take-cover', '--json',
                json.dumps({'case': 'case-5', 'order': 'box-1', 'reader': 'archive'})]
        entry = subprocess.run(argv, capture_output=True, text=True, check=True, timeout=5,
                               env=os.environ | {'PYTHONPATH': str(SOURCE)})
        receipt = json.loads(entry.stdout)['acknowledgement']['receipt']
        server = create_server(self.book, '127.0.0.1', 0)
        flow = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        flow.start()
        try:
            root = f'http://127.0.0.1:{server.server_port}'
            with urlopen(root + '/healthz', timeout=3) as response:
                self.assertTrue(json.load(response)['ok'])
            with urlopen(root + '/routes', timeout=3) as response:
                routes = json.load(response)['operations']
            self.assertEqual(routes['/v1/take-annexes'], 'write')
            body = json.dumps({'case': 'case-5', 'order': 'box-1', 'reader': 'archive', 'receipt': receipt})
            request = Request(root + '/v1/take-annexes', data=body.encode(),
                              headers={'Content-Type': 'application/json'})
            with urlopen(request, timeout=3) as response:
                result = json.load(response)
            self.assertEqual(result['received_zones'], ['dock'])
            self.assertEqual(result['cover_receipt'], receipt)
        finally:
            server.shutdown()
            flow.join(2)
            server.server_close()
