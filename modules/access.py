"""Shared-secret guard for hosted deployments.

The Acode routes (/setup, and the catch-all that serves files) read any path on the machine
they run on. That is fine on your own phone, but not on a public address. So:

- Set APP_TOKEN and every route except /health needs it, as "Authorization: Bearer <token>"
  or an "X-App-Token: <token>" header.
- On Railway (RAILWAY_ENVIRONMENT_ID is set) with no APP_TOKEN, every route except /health
  answers 503, so the service can never be exposed unprotected by mistake.
- In Termux (no Railway variables, no APP_TOKEN) nothing changes.
"""
import hmac
import os

OPEN_PATHS = ("/health",)


def register(app):
    from flask import jsonify, request

    token = os.environ.get("APP_TOKEN", "")
    on_railway = bool(os.environ.get("RAILWAY_ENVIRONMENT_ID"))

    @app.before_request
    def _require_token():
        if request.method == "OPTIONS" or request.path in OPEN_PATHS:
            return None
        if not token:
            if on_railway:
                return jsonify({"error": "APP_TOKEN is not set on this service"}), 503
            return None
        supplied = request.headers.get("X-App-Token", "")
        auth = request.headers.get("Authorization", "")
        if not supplied and auth.lower().startswith("bearer "):
            supplied = auth[7:].strip()
        if not hmac.compare_digest(supplied.encode(), token.encode()):
            return jsonify({"error": "missing or wrong token"}), 401
        return None
