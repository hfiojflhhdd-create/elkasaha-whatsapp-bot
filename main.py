import os
import subprocess
import tempfile
import requests
from flask import Flask, request, jsonify
from google import genai
from google.genai import types

app = Flask(__name__)

WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "1555193064336799")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "my_verify_token")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

# اختيارات الصوت: "deep" (تخين) أو "high" (رفيع) أو "normal" (عادي)
VOICE_MODE = os.environ.get("VOICE_MODE", "deep").lower()

client = genai.Client(api_key=GEMINI_API_KEY)


def send_whatsapp_text(to: str, text: str):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text[:4000]},
    }
    requests.post(url, headers=headers, json=payload, timeout=30)


def transform_audio_pitch(audio_bytes: bytes, mime_type: str, mode: str):
    if mode not in ("deep", "high"):
        return audio_bytes, mime_type

    # ضبط حدة التغيير لتبعد الصوت عن النبرة المعتادة
    factor = 0.72 if mode == "deep" else 1.30
    filter_expr = f"asetrate=48000*{factor},aresample=48000"

    ext = ".ogg" if "ogg" in (mime_type or "").lower() else ".mp3"
    in_path = None
    out_path = None

    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f_in:
            f_in.write(audio_bytes)
            in_path = f_in.name

        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as f_out:
            out_path = f_out.name

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                in_path,
                "-af",
                filter_expr,
                "-c:a",
                "libopus",
                out_path,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        with open(out_path, "rb") as f_read:
            processed_bytes = f_read.read()

        return processed_bytes, "audio/ogg"

    except Exception as e:
        print("Pitch transform error:", e)
        return audio_bytes, mime_type

    finally:
        for path in (in_path, out_path):
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


def download_and_process_audio(media_id: str):
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    meta_res = requests.get(
        f"https://graph.facebook.com/v21.0/{media_id}",
        headers=headers,
        timeout=30,
    ).json()

    media_url = meta_res.get("url")
    mime_type = meta_res.get("mime_type", "audio/ogg")

    audio_bytes = requests.get(media_url, headers=headers, timeout=60).content
    return transform_audio_pitch(audio_bytes, mime_type, VOICE_MODE)


def ask_gemini(user_text: str = None, audio_bytes: bytes = None, mime_type: str = None):
    prompt = (
        "رد على المستخدم مباشرة بكلام عادي واضح ومختصر وبالعامية المصرية "
        "بدون مقدمات طويلة، وبأسلوب محايد لا يفترض جنس المتحدث."
    )
    contents = [prompt]

    if audio_bytes:
        contents.append(types.Part.from_bytes(data=audio_bytes, mime_type=mime_type))
    elif user_text:
        contents.append(user_text)
    else:
        return "معلش، مبعتش حاجة واضحة."

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=contents,
    )
    return response.text or "تمام."


@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        mode = request.args.get("hub.mode")
        token = request.args.get("hub.verify_token")
        challenge = request.args.get("hub.challenge")
        if mode == "subscribe" and token == VERIFY_TOKEN:
            return challenge, 200
        return "Forbidden", 403

    data = request.get_json(silent=True) or {}
    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for msg in value.get("messages", []):
                    sender = msg.get("from")
                    msg_type = msg.get("type")

                    if msg_type == "text":
                        text_body = msg.get("text", {}).get("body", "")
                        reply = ask_gemini(user_text=text_body)
                        send_whatsapp_text(sender, reply)

                    elif msg_type == "audio":
                        media_id = msg.get("audio", {}).get("id")
                        audio_bytes, mime_type = download_and_process_audio(media_id)
                        reply = ask_gemini(audio_bytes=audio_bytes, mime_type=mime_type)
                        send_whatsapp_text(sender, reply)
    except Exception as e:
        print("Error:", e)

    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
