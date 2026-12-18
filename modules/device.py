"""GET /device: phone details (including the IMEI where Android allows it) for the Termux copy.

Needs the Termux:API app and package (`pkg install termux-api`). The IMEI is private, so the
route only answers requests from the phone itself: a loopback client with no Origin header.
That keeps other devices on the network, and web pages open in a browser (which this
server's CORS settings would otherwise let read the reply), from getting it.
"""
import json
import shutil
import subprocess

COMMAND = "termux-telephony-deviceinfo"
_NO_VALUE = (None, "", "null", "unknown", "0")


def register(app):
    from flask import jsonify, request

    @app.route("/device", methods=["GET"])
    def device_info():
        if request.remote_addr not in ("127.0.0.1", "::1") or request.headers.get("Origin"):
            return jsonify({"error": "only available from the device itself"}), 403
        if not shutil.which(COMMAND):
            return jsonify({"error": f"{COMMAND} not found. Run this server in Termux with Termux:API installed (pkg install termux-api)."}), 503
        try:
            out = subprocess.run([COMMAND], capture_output=True, text=True, timeout=10)
            info = json.loads(out.stdout)
        except subprocess.TimeoutExpired:
            return jsonify({"error": f"{COMMAND} timed out"}), 504
        except ValueError:
            return jsonify({"error": f"{COMMAND} returned something unreadable", "detail": (out.stderr or out.stdout)[:300]}), 502

        imei = info.get("device_id")
        result = {"imei": None if imei in _NO_VALUE else imei, "info": info}
        if result["imei"] is None:
            result["note"] = "Android 10 and newer hide the IMEI from apps. Dial *#06# or open Settings > About phone."
        return jsonify(result), 200
