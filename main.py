import os
import json
import logging
import httpx
import redis

from flask import Flask, request
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

# 🔑 Configs
OPENAI_API_KEY       = os.environ.get("OPENAI_API_KEY")
ZAPI_INSTANCE_ID     = os.environ.get("ZAPI_INSTANCE_ID")
ZAPI_TOKEN           = os.environ.get("ZAPI_TOKEN")
REDIS_HOST           = os.environ.get("REDIS_HOST", "localhost")
GOOGLE_MAPS_KEY      = os.environ.get("GOOGLE_MAPS_API_KEY")
PRICE_PER_KM         = float(os.environ.get("PRICE_PER_KM", "3.5"))
BASE_FARE            = float(os.environ.get("BASE_FARE", "6.0"))

openai_client = OpenAI(api_key=OPENAI_API_KEY)

redis_client = redis.Redis(
    host=REDIS_HOST,
    port=6379,
    decode_responses=True
)

# -----------------------
# 📌 Sessão (Redis)
# -----------------------

def get_session(phone):
    data = redis_client.get(f"session:{phone}")
    return json.loads(data) if data else None

def save_session(phone, session):
    redis_client.setex(f"session:{phone}", 3600, json.dumps(session))

def clear_session(phone):
    redis_client.delete(f"session:{phone}")

# -----------------------
# 🗺️ Cálculo de rota (Google Maps)
# -----------------------

def calculate_route(origin, destination):
    try:
        url = "https://maps.googleapis.com/maps/api/distancematrix/json"
        params = {
            "origins": origin,
            "destinations": destination,
            "key": GOOGLE_MAPS_KEY,
            "language": "pt-BR",
            "units": "metric"
        }
        with httpx.Client(timeout=10.0) as http:
            resp = http.get(url, params=params)
            data = resp.json()

        element = data["rows"][0]["elements"][0]
        if element["status"] != "OK":
            return None

        distance_m   = element["distance"]["value"]
        duration_s   = element["duration"]["value"]
        distance_km  = distance_m / 1000
        duration_min = round(duration_s / 60)
        price        = round(BASE_FARE + (distance_km * PRICE_PER_KM), 2)

        return {
            "distance_km":       round(distance_km, 1),
            "duration_min":      duration_min,
            "price":             price,
            "origin_label":      data["origin_addresses"][0],
            "destination_label": data["destination_addresses"][0],
        }
    except Exception as e:
        logging.error(f"Erro Google Maps: {e}")
        return None

# -----------------------
# 🤖 IA — interpretar mensagem livre
# -----------------------

def interpret_message(user_text, context):
    system = (
        "Você é um assistente de um app de transporte chamado BR Leva. "
        "Dado o contexto da conversa e a mensagem do usuário, retorne um JSON com:\n"
        "- intent: 'confirm' | 'cancel' | 'address' | 'unknown'\n"
        "- value: (quando intent=address) o endereço normalizado em português\n"
        "Responda SOMENTE com o JSON, sem markdown, sem explicação."
    )
    prompt = f"Contexto atual: {context}\nMensagem do usuário: \"{user_text}\""

    try:
        resp = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": prompt}
            ],
            max_tokens=100,
            temperature=0
        )
        raw = resp.choices[0].message.content.strip()
        return json.loads(raw)
    except Exception as e:
        logging.error(f"Erro OpenAI: {e}")
        return {"intent": "unknown"}

# -----------------------
# 🚗 Fluxo de Conversa
# -----------------------

def handle_conversation(phone, message):
    if not message or not message.strip():
        return "Não recebi sua mensagem. Tente novamente. 😊"

    session = get_session(phone) or {
        "step":        "start",
        "origin":      None,
        "destination": None,
        "route":       None
    }

    step = session["step"]

    # Cancelamento global
    if message.strip().lower() in ["cancelar", "cancel", "0", "sair"]:
        clear_session(phone)
        return "❌ Atendimento encerrado. Quando quiser uma corrida, é só me chamar! 👋"

    if step == "start":
        session["step"] = "awaiting_origin"
        save_session(phone, session)
        return (
            "👋 Olá! Bem-vindo ao *BR Leva*! 🚗\n\n"
            "Me diga o endereço de *origem* (de onde você está saindo):\n\n"
            "_A qualquer momento, digite *cancelar* para encerrar._"
        )

    elif step == "awaiting_origin":
        parsed  = interpret_message(message, "usuário vai informar o endereço de origem")
        address = parsed.get("value", message).strip() if parsed.get("intent") == "address" else message.strip()
        session["origin"] = address
        session["step"]   = "awaiting_destination"
        save_session(phone, session)
        return (
            f"📍 *Origem:* {address}\n\n"
            "Agora me diga o endereço de *destino*:"
        )

    elif step == "awaiting_destination":
        parsed  = interpret_message(message, "usuário vai informar o endereço de destino")
        address = parsed.get("value", message).strip() if parsed.get("intent") == "address" else message.strip()
        session["destination"] = address
        save_session(phone, session)

        route = calculate_route(session["origin"], session["destination"])

        if route:
            session["route"] = route
            session["step"]  = "confirm"
            save_session(phone, session)
            return (
                f"🚗 *Resumo da corrida:*\n\n"
                f"📍 *Origem:* {route['origin_label']}\n"
                f"🏁 *Destino:* {route['destination_label']}\n\n"
                f"📏 Distância: {route['distance_km']} km\n"
                f"⏱ Tempo estimado: {route['duration_min']} min\n"
                f"💰 *Valor: R$ {route['price']:.2f}*\n\n"
                "Deseja confirmar a corrida?\n*SIM* para confirmar | *NÃO* para trocar o destino"
            )
        else:
            session["route"] = None
            session["step"]  = "confirm"
            save_session(phone, session)
            return (
                f"🚗 *Resumo da corrida:*\n\n"
                f"📍 *Origem:* {session['origin']}\n"
                f"🏁 *Destino:* {session['destination']}\n\n"
                f"💰 *Valor: R$ {BASE_FARE:.2f}* (tarifa base)\n\n"
                "Deseja confirmar?\n*SIM* para confirmar | *NÃO* para trocar o destino"
            )

    elif step == "confirm":
        parsed = interpret_message(message, "usuário vai confirmar ou cancelar a corrida")
        intent = parsed.get("intent", "unknown")
        lower  = message.strip().lower()

        if intent == "confirm" or lower in ["sim", "s", "yes", "ok", "confirmar"]:
            clear_session(phone)
            return (
                "✅ *Corrida confirmada!*\n\n"
                "Seu motorista está a caminho 🚗💨\n"
                "Você receberá atualizações em breve.\n\n"
                "_Obrigado por escolher o BR Leva!_ 🙏"
            )
        elif intent == "cancel" or lower in ["não", "nao", "n", "no", "trocar"]:
            session["step"]        = "awaiting_destination"
            session["destination"] = None
            session["route"]       = None
            save_session(phone, session)
            return "Ok! Me informe o novo endereço de *destino*:"
        else:
            return "Por favor, responda *SIM* para confirmar ou *NÃO* para trocar o destino."

    return "Não entendi. Digite *cancelar* para recomeçar."

# -----------------------
# 📲 Enviar mensagem (Z-API)
# -----------------------

def send_whatsapp(phone, message):
    if not ZAPI_INSTANCE_ID or not ZAPI_TOKEN:
        logging.warning("Z-API não configurado.")
        return

    url = f"https://api.z-api.io/instances/{ZAPI_INSTANCE_ID}/token/{ZAPI_TOKEN}/send-text"

    try:
        with httpx.Client(timeout=10.0) as http:
            resp = http.post(url, json={"phone": phone, "message": message})
            logging.info("Z-API status: %s", resp.status_code)
    except Exception as e:
        logging.error(f"Erro ao enviar Z-API: {e}")

# -----------------------
# 🔗 Webhook (Z-API)
# -----------------------

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.json

    try:
        # Z-API envia diretamente no payload
        phone   = data.get("phone", "")
        text    = data.get("body", "").strip()
        is_from_me = data.get("fromMe", False)

        # Ignora mensagens enviadas pelo próprio bot
        if is_from_me:
            return {"status": "ok"}

        # Ignora grupos
        if data.get("isGroupMsg", False):
            return {"status": "ok"}

        # Ignora mídia
        msg_type = data.get("type", "text")
        if msg_type not in ("text", "chat"):
            send_whatsapp(phone, "Por favor, envie apenas mensagens de texto. 😊")
            return {"status": "ok"}

        if not phone or not text:
            return {"status": "ok"}

        response = handle_conversation(phone, text)
        send_whatsapp(phone, response)

    except Exception as e:
        logging.error("Erro no webhook: %s", e)

    return {"status": "ok"}


@app.route("/health", methods=["GET"])
def health():
    return {"status": "healthy"}

# -----------------------

if __name__ == "__main__":
    app.run(port=8080, debug=False)
