import os
from datetime import datetime

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)
API_KEY = os.getenv("NOTIFY_API_KEY", "")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
LOG = []   # oddiy xotira jurnali (demo uchun)


@app.route("/health")
def health():
    return jsonify(status="ok", service="notifier")


@app.route("/notify", methods=["POST"])
def notify():
    if API_KEY and request.headers.get("X-API-Key") != API_KEY:
        return jsonify(error="unauthorized"), 401
    data = request.get_json(silent=True) or {}
    if not data.get("message") or not data.get("student_id"):
        return jsonify(error="message va student_id majburiy"), 400
    sent = False
    contact = str(data.get("contact") or "")
    if BOT_TOKEN and contact.lstrip("-").isdigit():
        try:
            r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                              json={"chat_id": contact, "text": data["message"]}, timeout=3)
            sent = r.ok
        except requests.RequestException:
            sent = False
    LOG.append({"time": datetime.now().isoformat(timespec="seconds"),
                "student": data.get("student_name"), "message": data["message"], "telegram_sent": sent})
    return jsonify(status="queued", telegram_sent=sent), 201


@app.route("/notifications")
def notifications():
    return jsonify(LOG[-50:])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5001)))
