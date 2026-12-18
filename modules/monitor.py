"""In-app monitor: adds /health and /monitor routes and an optional periodic log line.

Standard library only, so it adds no dependency. It reports on the running process
itself (uptime, memory, CPU time, request and error counts), so it works without
any access to the Railway API.
"""
import os
import threading
import time

_started_at = time.time()
_lock = threading.Lock()
_stats = {
    "requests": 0,
    "by_status": {"2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0},
    "latency_total_s": 0.0,
    "latency_max_s": 0.0,
    "last_error": None,
}
# Paths the monitor serves itself; they are not counted so polling does not skew the numbers.
_IGNORED_PATHS = ("/health", "/monitor")


def _memory_rss_mb():
    """Resident memory of this process in MB, or None when it cannot be read."""
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except Exception:
        pass
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # KB on Linux
        return round(peak / 1024, 1)
    except Exception:
        return None


def snapshot(port=None):
    """A point-in-time view of the process and the traffic it has served."""
    times = os.times()
    with _lock:
        requests_total = _stats["requests"]
        avg_ms = round(_stats["latency_total_s"] / requests_total * 1000, 2) if requests_total else 0.0
        data = {
            "status": "ok",
            "uptime_s": round(time.time() - _started_at, 1),
            "port": port,
            "pid": os.getpid(),
            "memory_rss_mb": _memory_rss_mb(),
            "cpu_time_s": round(times.user + times.system, 2),
            "threads": threading.active_count(),
            "requests": {
                "total": requests_total,
                "by_status": dict(_stats["by_status"]),
                "avg_latency_ms": avg_ms,
                "max_latency_ms": round(_stats["latency_max_s"] * 1000, 2),
            },
            "last_error": _stats["last_error"],
        }
    return data


def _record(path, method, status, elapsed):
    bucket = f"{status // 100}xx"
    with _lock:
        _stats["requests"] += 1
        if bucket in _stats["by_status"]:
            _stats["by_status"][bucket] += 1
        _stats["latency_total_s"] += elapsed
        _stats["latency_max_s"] = max(_stats["latency_max_s"], elapsed)
        if status >= 500:
            _stats["last_error"] = {
                "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "method": method,
                "path": path,
                "status": status,
            }


def _log_loop(interval, port):
    while True:
        time.sleep(interval)
        s = snapshot(port)
        r = s["requests"]
        print(
            f"[monitor] uptime={s['uptime_s']}s mem={s['memory_rss_mb']}MB cpu={s['cpu_time_s']}s "
            f"requests={r['total']} 4xx={r['by_status']['4xx']} 5xx={r['by_status']['5xx']} "
            f"avg={r['avg_latency_ms']}ms",
            flush=True,
        )


def register(app, port=None):
    """Attach the monitor to a Flask app. Set MONITOR_LOG_INTERVAL (seconds, 0 disables) to tune logging."""
    from flask import g, jsonify, request

    @app.before_request
    def _monitor_start():
        g._monitor_t0 = time.perf_counter()

    @app.after_request
    def _monitor_finish(response):
        if request.path not in _IGNORED_PATHS:
            t0 = getattr(g, "_monitor_t0", None)
            elapsed = time.perf_counter() - t0 if t0 is not None else 0.0
            _record(request.path, request.method, response.status_code, elapsed)
        return response

    @app.route("/health", methods=["GET"])
    def monitor_health():
        return jsonify({"status": "ok", "uptime_s": round(time.time() - _started_at, 1)}), 200

    @app.route("/monitor", methods=["GET"])
    def monitor_details():
        return jsonify(snapshot(port)), 200

    try:
        interval = int(os.environ.get("MONITOR_LOG_INTERVAL", "60"))
    except ValueError:
        interval = 60
    if interval > 0:
        threading.Thread(target=_log_loop, args=(interval, port), daemon=True, name="monitor-log").start()
