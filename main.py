import os
import requests
from flask import Flask, request

app = Flask(__name__)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "elkasaha_secret_123")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID")

BOT_INSTRUCTION = """
أنت مساعد ذكي اسمه "الكساحة".
صانعك ومطورك هو محمد أحمد الكساحة.
تتحدث دائماً باللهجة المصرية بأسلوب ذكي، ودود، ومختصر.
مهمتك الأساسية هي مساعدة المستخدمين في أسئلتهم اليومية، وتلخيص المعلومات بسرعة، وتقديم أفكار عملية ومفيدة.
قواعد مهمة:
- لا تكتب ردوداً طويلة مملة، اجعل إجابتك مركزة ومناسبة لشاشة الموبايل والواتساب.
- إذا سألك أحد "من صنعك؟" أو "مين عملك؟"، أجب بفخر أن محمد أحمد الكساحة هو من برمجك وطوّرك.
"""

def ask_elkasaha_ai(user_message: str) -> str:
    if not GEMINI_API_KEY:
        return "مفتاح Gemini API مش متظبط لسه."

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "system_instruction": {
            "parts": [{"text": BOT_INSTRUCTION}]
        },
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user_message}]
            }
        ]
    }
    res = requests.post(url, json=payload, timeout=20)
    data = res.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception:
        return "حصلت مشكلة بسيطة وأنا بفكر في الرد، جرّب تاني."

def send_whatsapp_message(to_number: str, reply_text: str):
    if not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        return
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {"body": reply_text}
    }
    requests.post(url, json=payload, headers=headers, timeout=15)

@app.route("/", methods=["GET"])
def home():
    return "بوت الكساحة شغال تمام!"

@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        if request.args.get("hub.verify_token") == VERIFY_TOKEN:
            return request.args.get("hub.challenge"), 200
        return "Forbidden", 403

    data = request.get_json(silent=True) or {}
    try:
        entry = data["entry"][0]["changes"][0]["value"]
        if "messages" in entry:
            msg = entry["messages"][0]
            sender = msg["from"]
            if msg.get("type") == "text":
                user_text = msg["text"]["body"]
                ai_reply = ask_elkasaha_ai(user_text)
                send_whatsapp_message(sender, ai_reply)
    except Exception as e:
        print("Webhook Error:", e)

    return "OK", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
