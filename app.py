"""
Load-test backend: a small dynamic Flask app for load-balancing / performance labs.

Endpoints:
  GET /                 Dynamic page showing which backend answered
  GET /cpu?n=200000     CPU-intensive work (prime counting up to n)
  GET /cpu?ms=500       CPU burn for a fixed duration (milliseconds)
  GET /memory?mb=50&hold=2   Allocate mb megabytes, hold for `hold` seconds
  GET /info             JSON identity of the backend (hostname, IP, PID, uptime)
  GET /health           Health check (200 OK, or 503 if marked unhealthy)
  POST /health/toggle   Flip health status (to test failover)
"""
import math
import os
import platform
import socket
import threading
import time
from datetime import datetime, timezone

from flask import Flask, jsonify, request, render_template_string

app = Flask(__name__)

SERVER_NAME = os.environ.get("SERVER_NAME", socket.gethostname())
START_TIME = time.time()
MAX_CPU_N = int(os.environ.get("MAX_CPU_N", 5_000_000))
MAX_CPU_MS = int(os.environ.get("MAX_CPU_MS", 10_000))
MAX_MEMORY_MB = int(os.environ.get("MAX_MEMORY_MB", 1024))
MAX_HOLD_S = int(os.environ.get("MAX_HOLD_S", 30))

_state = {"healthy": True, "requests": 0}
_lock = threading.Lock()


def _ip():
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "unknown"


def identity():
    return {
        "server": SERVER_NAME,
        "hostname": socket.gethostname(),
        "ip": _ip(),
        "pid": os.getpid(),
        "python": platform.python_version(),
        "uptime_s": round(time.time() - START_TIME, 1),
        "requests_served": _state["requests"],
        "time": datetime.now(timezone.utc).isoformat(),
    }


def _int_arg(name, default, lo, hi):
    try:
        v = int(request.args.get(name, default))
    except ValueError:
        v = default
    return max(lo, min(v, hi))


@app.before_request
def count():
    with _lock:
        _state["requests"] += 1


@app.after_request
def add_header(resp):
    resp.headers["X-Backend-Server"] = SERVER_NAME
    return resp


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>{{ i.server }}</title>
<style>body{font-family:sans-serif;max-width:640px;margin:40px auto;padding:0 16px}
.box{border:2px solid #2b6cb0;border-radius:8px;padding:16px}h1{color:#2b6cb0}
td{padding:4px 12px 4px 0}code{background:#eee;padding:2px 4px}</style></head><body>
<h1>Served by: {{ i.server }}</h1><div class="box"><table>
{% for k, v in i.items() %}<tr><td><b>{{ k }}</b></td><td>{{ v }}</td></tr>{% endfor %}
</table></div><p>Random value this request: <b>{{ rnd }}</b></p>
<p>Try: <code>/cpu?n=500000</code> · <code>/cpu?ms=500</code> ·
<code>/memory?mb=100&hold=3</code> · <code>/info</code> · <code>/health</code></p>
</body></html>"""


@app.route("/")
def index():
    return render_template_string(PAGE, i=identity(), rnd=os.urandom(4).hex())


@app.route("/info")
def info():
    return jsonify(identity())


@app.route("/cpu")
def cpu():
    start = time.perf_counter()
    if "ms" in request.args:
        ms = _int_arg("ms", 500, 1, MAX_CPU_MS)
        deadline = start + ms / 1000
        x = 0.0
        while time.perf_counter() < deadline:
            x += math.sqrt(12345.6789) * math.sin(x)
        result = {"mode": "duration", "ms": ms}
    else:
        n = _int_arg("n", 200_000, 2, MAX_CPU_N)
        sieve = bytearray([1]) * (n + 1)
        sieve[0:2] = b"\x00\x00"
        for p in range(2, math.isqrt(n) + 1):
            if sieve[p]:
                sieve[p * p :: p] = bytes(len(range(p * p, n + 1, p)))
        # extra pure-Python loop so it is genuinely CPU-bound
        total = sum(i * i % 7 for i in range(n))
        result = {"mode": "primes", "n": n, "primes": sum(sieve), "checksum": total}
    result["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 2)
    result["server"] = SERVER_NAME
    return jsonify(result)


@app.route("/memory")
def memory():
    mb = _int_arg("mb", 50, 1, MAX_MEMORY_MB)
    hold = _int_arg("hold", 2, 0, MAX_HOLD_S)
    start = time.perf_counter()
    block = bytearray(mb * 1024 * 1024)
    for i in range(0, len(block), 4096):  # touch every page so RAM is really used
        block[i] = 1
    time.sleep(hold)
    size = len(block)
    del block
    return jsonify({
        "allocated_mb": mb, "bytes": size, "held_s": hold,
        "elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
        "server": SERVER_NAME,
    })


@app.route("/health")
def health():
    body = {"status": "ok" if _state["healthy"] else "unhealthy",
            "server": SERVER_NAME, "uptime_s": round(time.time() - START_TIME, 1)}
    return jsonify(body), (200 if _state["healthy"] else 503)


@app.route("/health/toggle", methods=["POST"])
def toggle():
    _state["healthy"] = not _state["healthy"]
    return jsonify({"healthy": _state["healthy"], "server": SERVER_NAME})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
