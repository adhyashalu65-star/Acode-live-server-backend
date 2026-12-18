"""Claude through the Anthropic API: adds POST /ai/chat and GET /ai/status.

The key is read from ANTHROPIC_API_KEY (set it in the Railway service's Variables, or
export it before starting the server in Termux). Without it the routes answer 503 and say
which variable is missing; the rest of the live server keeps working.
Set ANTHROPIC_MODEL to use a different model.
"""
import os

DEFAULT_MODEL = "claude-sonnet-4-5"
DEFAULT_MAX_TOKENS = 1024
MAX_TOKENS_LIMIT = 4096

_client = None


def _get_client():
    """Build the anthropic.Anthropic client on first use, so a missing key or package
    never stops the server from starting."""
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    return _client


def register(app):
    from flask import jsonify, request

    @app.route("/ai/status", methods=["GET"])
    def ai_status():
        return jsonify({
            "configured": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "model": os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL),
        }), 200

    @app.route("/ai/chat", methods=["POST"])
    def ai_chat():
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return jsonify({"error": "ANTHROPIC_API_KEY is not set"}), 503

        data = request.get_json(silent=True) or {}
        messages = data.get("messages")
        prompt = data.get("prompt")
        if not messages and isinstance(prompt, str) and prompt.strip():
            messages = [{"role": "user", "content": prompt}]
        if not isinstance(messages, list) or not messages:
            return jsonify({"error": "send {\"prompt\": \"...\"} or {\"messages\": [{\"role\": \"user\", \"content\": \"...\"}]}"}), 400

        try:
            max_tokens = min(int(data.get("max_tokens", DEFAULT_MAX_TOKENS)), MAX_TOKENS_LIMIT)
        except (TypeError, ValueError):
            return jsonify({"error": "max_tokens must be a number"}), 400

        kwargs = {
            "model": os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL),
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if isinstance(data.get("system"), str) and data["system"].strip():
            kwargs["system"] = data["system"]

        try:
            import anthropic
            reply = _get_client().messages.create(**kwargs)
        except anthropic.APIStatusError as e:
            return jsonify({"error": e.message, "status": e.status_code}), 502 if e.status_code >= 500 else e.status_code
        except anthropic.APIConnectionError as e:
            return jsonify({"error": "could not reach the Anthropic API", "detail": str(e)}), 502

        text = "".join(block.text for block in reply.content if block.type == "text")
        return jsonify({
            "text": text,
            "model": reply.model,
            "stop_reason": reply.stop_reason,
            "usage": {"input_tokens": reply.usage.input_tokens, "output_tokens": reply.usage.output_tokens},
        }), 200
