import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest.mock import patch

import history

JOB = "12345678-1234-4321-8123-123456789abc"
EMPTY = {"queue_running": [], "queue_pending": []}


class JobStatus(unittest.TestCase):
    def test_active_never_reads_history(self):
        for state in ("pending", "running"):
            queue = dict(EMPTY, **{"queue_" + state: [[1, JOB, "private"]]})
            with patch("history._local_json", return_value=queue) as read:
                self.assertEqual(history.local_job(JOB), state)
                read.assert_called_once_with("/queue")

    def test_unknown_or_terminal(self):
        for done, code, expected in [(True, "success", "succeeded"), (False, "error", "failed"),
                                     (True, "error", "unknown"), (1, "success", "unknown"),
                                     (False, "success", "unknown")]:
            record = {JOB: {"status": {"completed": done, "status_str": code}}}
            with patch("history._local_json", side_effect=[EMPTY, record]):
                self.assertEqual(history.local_job(JOB), expected)
        with patch("history._local_json", side_effect=[EMPTY, {}]):
            self.assertEqual(history.local_job(JOB), "unknown")

    def test_reject_ambiguous_or_corrupt(self):
        both = {"queue_running": [[1, JOB]], "queue_pending": [[1, JOB]]}
        for replies in [[both], [{}], [dict(EMPTY, queue_pending=[{}])],
                        [EMPTY, {"other": {}}], [EMPTY, {JOB: {"status": []}}],
                        [EMPTY, {JOB: {"prompt": [1, "other"], "status": {}}}]]:
            with patch("history._local_json", side_effect=replies), self.assertRaises(ValueError):
                history.local_job(JOB)

    def test_invalid_input_never_connects(self):
        for args in [[""], ["../private"], [JOB + "?x"], [JOB, "--videos"], [JOB, "--local"]]:
            with patch("history.http.client.HTTPConnection") as connect, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    history.main(["--job", *args])
                connect.assert_not_called()

    def test_loopback_cli(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                result = {"queue_running": [[1, "other"]], "queue_pending": []}
                if self.path != "/queue":
                    result = {JOB: {"prompt": [1, JOB, "private"],
                                    "status": {"completed": True, "status_str": "success"}}}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())

            def log_message(self, *args):
                pass

        out = io.StringIO()
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            def connect(host, port, timeout):
                self.assertEqual((host, port, timeout), ("127.0.0.1", 8188, 5))
                return HTTPConnection(*server.server_address, timeout=2)

            worker = Thread(target=server.serve_forever, args=(0.01,))
            worker.start()
            try:
                with patch("history.http.client.HTTPConnection", connect), redirect_stdout(out):
                    history.main(["--job", JOB])
            finally:
                server.shutdown()
                worker.join()
        self.assertEqual(requests, ["/queue", "/history/" + JOB])
        self.assertEqual(json.loads(out.getvalue()), {"state": "succeeded"})
