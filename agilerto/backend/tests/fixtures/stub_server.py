"""A tiny stand-in for the real server, used only by tests/test_launcher.py.

The tests cannot assume FastAPI is installed, and they need to crash and hang the "server" on purpose.
Control files (paths come from the environment):
  STUB_CRASH_FILE  if this file appears, the server deletes it and exits with code 3
  STUB_HANG_FILE   while this file exists, health requests are never answered
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = os.environ.get("AGILERTO_HOST", "127.0.0.1")
PORT = int(os.environ["AGILERTO_PORT"])
CRASH = os.environ.get("STUB_CRASH_FILE", "")
HANG = os.environ.get("STUB_HANG_FILE", "")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        while HANG and os.path.exists(HANG):
            time.sleep(0.2)
        body = json.dumps({"status": "ok", "pid": os.getpid()}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def watch():
    while True:
        if CRASH and os.path.exists(CRASH):
            os.remove(CRASH)
            os._exit(3)
        time.sleep(0.2)


threading.Thread(target=watch, daemon=True).start()
ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
