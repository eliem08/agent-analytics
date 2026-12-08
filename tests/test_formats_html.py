"""Cloudflare, Vercel and generic JSON logs; the one-file HTML report."""

import contextlib
import io
import json
import pathlib
import tempfile
import unittest

from agent_analytics.__main__ import main
from agent_analytics.core import analyze, parse_line
from agent_analytics.report_html import render

EX = pathlib.Path(__file__).resolve().parent.parent / "examples"


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = main(list(argv))
    return code, out.getvalue()


class FormatTests(unittest.TestCase):
    def test_cloudflare_logpush(self):
        rep = analyze((EX / "cloudflare.ndjson").read_text(encoding="utf-8").splitlines())
        self.assertEqual((rep["total_hits"], rep["agent_hits"], rep["unparsed_lines"]), (4, 3, 0))
        claude = next(a for a in rep["agents"] if a["name"] == "ClaudeBot")
        self.assertEqual(claude["error_paths"], [("/docs/old", 1)])
        self.assertEqual(claude["special_files"], {"llms.txt": 1})

    def test_vercel_log_drain(self):
        rep = analyze((EX / "vercel.ndjson").read_text(encoding="utf-8").splitlines())
        self.assertEqual((rep["total_hits"], rep["agent_hits"]), (2, 1))
        self.assertEqual(rep["agents"][0]["name"], "PerplexityBot")

    def test_generic_json_and_junk(self):
        hit = parse_line(
            json.dumps(
                {
                    "remote_addr": "1.2.3.4",
                    "http_user_agent": "GPTBot/1.2",
                    "request_uri": "https://example.com/a?b=1",
                    "status": "404",
                    "body_bytes_sent": "10",
                }
            )
        )
        self.assertEqual((hit.path, hit.status, hit.bytes, hit.ip), ("/a?b=1", 404, 10, "1.2.3.4"))
        for junk in ('{"status": "x", "path": "/"}', "{not json", '["a"]', '{"path": "/"}'):
            self.assertIsNone(parse_line(junk), junk)
        classic = (EX / "access.log").read_text(encoding="utf-8").splitlines()[0]
        self.assertIsNotNone(parse_line(classic))  # the classic format still works


class HtmlTests(unittest.TestCase):
    def test_report_is_escaped_and_complete(self):
        lines = [
            json.dumps(
                {
                    "ClientIP": "9.9.9.9",
                    "ClientRequestPath": "/<script>alert(1)</script>",
                    "ClientRequestUserAgent": "GPTBot/1.2",
                    "EdgeResponseStatus": 200,
                }
            )
        ]
        page = render(analyze(lines), "<title>")
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;alert", page)
        self.assertIn("GPTBot", page)
        self.assertNotIn("<script", page.split("<body>")[1])

    def test_cli_writes_html_for_files_and_live_feed(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "r.html"
            code, text = run("report", str(EX / "cloudflare.ndjson"), "--out", str(out))
            self.assertEqual(code, 0, text)
            self.assertIn("ClaudeBot", out.read_text(encoding="utf-8"))
            folder = pathlib.Path(tmp) / "ingest"
            code, _ = run("live-report", "--store", str(folder), "--out", str(out))
            self.assertEqual(code, 0)
            self.assertIn("No AI agents", out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
