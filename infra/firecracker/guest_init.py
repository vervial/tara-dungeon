#!/usr/local/bin/python3
"""Boot the smoke guest, relay permitted HTTP over vsock, return its result."""

import fcntl
import json
import os
import select
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import traceback


def vsock_family() -> int:
    """Fail before guest setup on hosts without Linux virtual sockets."""
    if not hasattr(socket, "AF_VSOCK"):
        raise RuntimeError("Firecracker guest requires Linux with AF_VSOCK support")
    return socket.AF_VSOCK


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(vsock_family(), socket.SOCK_STREAM) as upstream:
            upstream.connect((2, 8000))
            while True:
                ready, _, _ = select.select([self.request, upstream], [], [], 90)
                if not ready:
                    return
                for source in ready:
                    chunk = source.recv(65536)
                    if not chunk:
                        return
                    (upstream if source is self.request else self.request).sendall(chunk)


def main():
    vsock_family()
    subprocess.run(["mount", "-t", "proc", "proc", "/proc"], check=True)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        fcntl.ioctl(sock, 0x8914, struct.pack("16sH14x", b"lo", 1))
    with socket.socket(vsock_family(), socket.SOCK_STREAM) as control:
        control.connect((2, 9000))
        stream = control.makefile("rb")
        config = json.loads(stream.readline())
        server = socketserver.ThreadingTCPServer(("127.0.0.1", 18080), Relay)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        os.environ.update(config["env"])
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            os.environ[name] = "http://127.0.0.1:18080"
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = ""
        os.chdir("/opt/tara")
        sys.path.insert(0, "/opt/tara")
        sys.path.insert(0, "/opt/tara/.venv/lib/python3.13/site-packages")
        try:
            from tara_dungeon.agent.smoke import run_smoke

            result = run_smoke(config["model"], config["trace"])
        except Exception:
            result = {"passed": False, "error": traceback.format_exc()}
        control.sendall((json.dumps(result) + "\n").encode())
    # PID 1 must stay alive until the host stops Firecracker after receiving the result.
    threading.Event().wait()


if __name__ == "__main__":
    main()
