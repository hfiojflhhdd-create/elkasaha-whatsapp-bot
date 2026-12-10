import os
import requests
from flask import Flask, request

app = Flask(__name__)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "elkasaha_secret")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID")

BOT_INSTRUCTION = """
أنت مساعد ذكي اسمه "الكساحة".
صانعك ومطورك هو محمد أحمد الكساحة.
أجب بوضوح واختصار ومساعدة، وباللغة العربية بشكل طبيعي.
"""

GEMINI_MODEL = "gemini-3.5-flash-lite"


def ask_gemini(user_text: str) -> str:
    if not GEMINI_API_KEY:
        return "Missing GEMINI_API_KEY in environment variables."

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "system_instruction": {
            "parts": [{"text": BOT_INSTRUCTION.strip()}]
        },
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user_text}]
            }
        ]
    }

    try:
        res = requests.post(url, json=payload, timeout=30)
        data = res.json() if res.content else {}
        if res.status_code != 200:
            print(f"Gemini API Error: {res.status_code} {data}", flush=True)
            return None

        candidates = data.get("candidates", [])
        if not candidates:
            print(f"Gemini empty candidates: {data}", flush=True)
            return None

        parts = candidates[0].get("content", {}).get("parts", [])
        reply = "".join(p.get("text", "") for p in parts).strip()
        return reply or None
    except Exception as e:
        print(f"Gemini request exception: {e}", flush=True)
        return None


def send_whatsapp_message(to_number: str, text: str) -> None:
    if not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        print("Missing WHATSAPP_TOKEN or PHONE_NUMBER_ID", flush=True)
        return

    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {"body": text[:4096]},
    }

    try:
        res = requests.post(url, headers=headers, json=payload, timeout=20)
        if res.status_code >= 300:
            print(f"WhatsApp API Error: {res.status_code} {res.text}", flush=True)
        else:
            print(f"Sent WhatsApp reply to {to_number}", flush=True)
    except Exception as e:
        print(f"WhatsApp send exception: {e}", flush=True)


@app.route("/", methods=["GET"])
def home():
    return "El-Kasaha WhatsApp Bot is running.", 200


@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        mode = request.args.get("hub.mode")
        token = request.args.get("hub.verify_token")
        challenge = request.args.get("hub.challenge")
        if mode == "subscribe" and token == VERIFY_TOKEN and challenge:
            return challenge, 200
        return "Forbidden", 403

    data = request.get_json(silent=True) or {}
    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for msg in value.get("messages", []):
                    if msg.get("type") == "text":
                        sender = msg.get("from")
                        text_body = (msg.get("text") or {}).get("body", "").strip()
                        print(f"Incoming message from: {sender} Text: {text_body}", flush=True)

                        if sender and text_body:
                            reply = ask_gemini(text_body)
                            if reply:
                                send_whatsapp_message(sender, reply)
    except Exception as e:
        print(f"Webhook processing error: {e}", flush=True)

    return "EVENT_RECEIVED", 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
