"""Optional real-browser regressions for session state and account navigation.

Requires Node's playwright package and Chromium (or FORAGE_TEST_CHROME).
NODE_PATH can point to an existing Playwright installation. All requests use
the normal test artifact tree and a throwaway account database on loopback.
"""

import os
from pathlib import Path
import shutil
import socket
import subprocess
import threading
import time

import pytest
import uvicorn


def run_browser_test(make_client, script):
    node = shutil.which("node")
    if not node or subprocess.run(
        [node, "-e", "require('playwright')"], capture_output=True,
    ).returncode:
        pytest.skip("Account UI checks require Node and Playwright")

    app = make_client().app
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started, "The isolated browser-test server did not start"
            result = subprocess.run(
                [node, "--test", str(Path(__file__).with_name(script))],
                env={**os.environ, "FORAGE_UI_TEST_URL": f"http://127.0.0.1:{port}"},
                capture_output=True, text=True, timeout=120,
            )
            assert result.returncode == 0, result.stdout + result.stderr
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive(), "The browser-test server did not stop"


def test_account_ui(make_client):
    run_browser_test(make_client, "account_ui.cjs")
