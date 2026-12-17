import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest.mock import patch

import history


class LocalHistory(unittest.TestCase):
    def invoke(self, body, status=200, extra=0):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                self.send_response(status)
                self.send_header("Content-Length", str(len(body) + extra))
                self.send_header("Location", "/private")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        out, err = io.StringIO(), io.StringIO()
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = Thread(target=server.serve_forever, args=(0.01,))
            worker.start()
            try:
                with patch("history.http.client.HTTPConnection",
                           return_value=HTTPConnection(*server.server_address, timeout=2)) as connect:
                    with redirect_stdout(out), redirect_stderr(err):
                        try:
                            history.main(["--local", "--videos"])
                        except SystemExit as exc:
                            self.assertEqual(exc.code, 1)
                    connect.assert_called_once_with("127.0.0.1", 8188, timeout=5)
            finally:
                server.shutdown()
                worker.join()
        self.assertEqual(requests, ["/history?max_items=100"])
        self.assertNotIn("private", out.getvalue() + err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_loopback_report(self):
        out, err = self.invoke(b'{"private":{"status":{"status_str":"error"}}}')
        self.assertEqual(err, "")
        self.assertEqual(json.loads(out)["excluded"]["failed"], 1)

    def test_reject_bad_responses(self):
        for case in [(b"private", 302), (b"private", 500), (b"private",),
                     (b"[]",), (b"{}", 200, 1)]:
            with self.subTest(case=case):
                out, err = self.invoke(*case)
                self.assertFalse(out)
                self.assertTrue(err)

    def test_limit(self):
        with patch.object(history, "MAX_HISTORY_BYTES", 2):
            self.assertFalse(self.invoke(b"{}")[1])
            self.assertTrue(self.invoke(b"{} ")[1])

    def test_timeout(self):
        with patch("history.http.client.HTTPConnection") as connect:
            conn = connect.return_value
            conn.request.side_effect = TimeoutError("private")
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit) as exc:
                history.main(["--local"])
            self.assertEqual(exc.exception.code, 1)
            self.assertNotIn("private", err.getvalue())
            conn.close.assert_called_once()
