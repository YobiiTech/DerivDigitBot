import os
import logging
from flask import Flask, Response, jsonify, request
from dashboard import build_dashboard
from cloud_collector import get_status

app = Flask(__name__)

logger = logging.getLogger(__name__)




@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/")
def home():
    symbol = request.args.get("symbol", "R_100")
    page = build_dashboard(symbol)
    return Response(page, mimetype="text/html")


@app.route("/healthz")
def health():
    return jsonify({
        "status": "ok",
        "application": "Deriv Digit Intelligence"
    })


@app.route("/feed-status")
def feed_status():
    status = get_status()
    logger.warning("FEED STATUS REQUEST: pid=%s status=%s ticks=%s", os.getpid(), status["status"], status["ticks_received"])
    return jsonify(status)


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", 8000)),
        debug=False
    )
