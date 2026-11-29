#!/usr/bin/env python3
"""Deterministic llama-server-shaped fixture for process ownership tests."""
import json
import os
from pathlib import Path
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


def option(name, default=None):
    values = sys.argv[1:]
    for index, value in enumerate(values[:-1]):
        if value == name:
            return values[index + 1]
    return default


pid_file = os.environ.get("CXF_TEST_CHILD_PID_FILE")
if pid_file:
    Path(pid_file).write_text(str(os.getpid()) + "\n")


class Handler(BaseHTTPRequestHandler):
    def reply(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.reply({"status": "ok"})
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length))
        assert request["model"] == "tiny"
        self.reply({"choices": [{"message": {"role": "assistant",
                                              "content": "OWNED_ANSWER"}}]})

    def log_message(self, _fmt, *_args):
        pass


HTTPServer(("127.0.0.1", int(option("--port", "0"))), Handler).serve_forever()
