import json
import logging
import time
import os

import paho.mqtt.client as mqtt
from pymongo import MongoClient, errors
from redis import StrictRedis
from twilio.rest import Client

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

BROKER_ADDRESS = "sensor-simulation-broker-1"
BROKER_PORT = 2883
TEMPERATURE_ALERT_THRESHOLD = 35.0
RECONNECT_DELAY = 5
MAX_RETRIES = 10

# Twilio Configuration
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_NUMBER = os.getenv("TWILIO_WHATSAPP_NUMBER")
TWILIO_RECIPIENT_NUMBER = os.getenv("TWILIO_RECIPIENT_NUMBER")

# Anti-spam (máx 1 alerta por minuto)
LAST_ALERT_TIME = {}

try:
    mongo_client = MongoClient("mongodb://sensor-simulation-mongodb-1/sensor_db", serverSelectionTimeoutMS=5000)
    mongo_client.server_info()
    db = mongo_client["sensor_db"]
    readings_collection = db["sensor_readings"]
    alerts_collection = db["alerts"]
    logger.info("MongoDB connection successful")
except Exception as e:
    logger.error(f"Failed to connect to MongoDB: {e}")
    exit(1)

try:
    redis_client = StrictRedis(
        host="redis",
        port=6379,
        decode_responses=True,
        socket_connect_timeout=5
    )
    redis_client.ping()
    logger.info("Redis connection successful")
except Exception as e:
    logger.error(f"Failed to connect to Redis: {e}")
    exit(1)

# Twilio Client
twilio_client = None
if TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN:
    try:
        twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        logger.info("✓ Twilio client initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Twilio: {e}")
else:
    logger.warning("⚠️ Twilio not configured (credentials missing)")


def send_critical_alert_whatsapp(payload):
    """Envía alerta crítica por WhatsApp (anti-spam: máx 1 por minuto)"""
    if not twilio_client:
        return

    device_id = payload.get("dispositivo_id", "unknown")
    current_time = time.time()
    last_alert = LAST_ALERT_TIME.get(device_id, 0)

    # Anti-spam: solo 1 alerta por minuto por dispositivo
    if current_time - last_alert < 60:
        return

    try:
        dht22 = payload.get("dht22", {})
        estado = payload.get("estado", {})

        temp = dht22.get("temperatura_c", "N/A")
        humedad = dht22.get("humedad_pct", "N/A")
        gas_mq2 = payload.get("mq2", {}).get("porcentaje", 0)
        llama = payload.get("ky026", {}).get("llama_do", False)

        mensaje = f"""🚨 ALERTA CRÍTICA - POSIBLE INCENDIO

Nivel de riesgo: CRITICO

⚠️ Condiciones críticas detectadas

📊 Detalles:
• Temperatura: {temp}°C
• Humedad: {humedad}%
• Gas detectado: {gas_mq2}%
• Llama: {'Sí ⚠️' if llama else 'No'}
• Ubicación: {device_id}"""

        result = twilio_client.messages.create(
            from_=f"whatsapp:{TWILIO_WHATSAPP_NUMBER}",
            to=f"whatsapp:{TWILIO_RECIPIENT_NUMBER}",
            body=mensaje
        )

        LAST_ALERT_TIME[device_id] = current_time
        logger.info(f"✓ WhatsApp alert sent (SID: {result.sid})")

    except Exception as e:
        logger.error(f"Error sending WhatsApp alert: {e}")


def classify_alert(value):
    try:
        temp_value = float(value)
        return temp_value > TEMPERATURE_ALERT_THRESHOLD
    except (ValueError, TypeError):
        logger.warning(f"Invalid temperature value: {value}")
        return False


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload)

        # Agregar timestamp_ms para compatibilidad con Grafana
        from datetime import datetime as dt
        timestamp_str = payload.get("timestamp", "")
        if timestamp_str:
            try:
                ts = dt.fromisoformat(timestamp_str.replace('Z', '+00:00'))
                payload["timestamp_ms"] = int(ts.timestamp() * 1000)
            except:
                payload["timestamp_ms"] = int(time.time() * 1000)
        else:
            payload["timestamp_ms"] = int(time.time() * 1000)

        payload["processed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")

        # Guardar documento completo en MongoDB
        result = readings_collection.insert_one(payload)
        payload["_id"] = str(result.inserted_id)

        # Guardar en Redis (últimas 10 lecturas)
        device_id = payload.get("dispositivo_id", "ESP32-thing")
        redis_client.lpush(device_id, json.dumps(payload))
        redis_client.ltrim(device_id, 0, 9)

        # Log resumen
        temp = payload.get("dht22", {}).get("temperatura_c", "N/A")
        risk = payload.get("estado", {}).get("nivel_riesgo", "UNKNOWN")
        critica = payload.get("estado", {}).get("alerta_critica", False)

        if critica:
            logger.warning(f"🚨 CRÍTICA: Temp {temp}°C, Riesgo {risk} - {device_id}")
            # Enviar alerta automática por WhatsApp
            send_critical_alert_whatsapp(payload)
        elif risk in ["ALERTA", "PRECAUCION"]:
            logger.warning(f"⚠️  {risk}: Temp {temp}°C - {device_id}")
        else:
            logger.info(f"✓ {risk}: Temp {temp}°C - {device_id}")

    except json.JSONDecodeError as e:
        logger.error(f"Failed to decode JSON message: {e}")
    except Exception as e:
        logger.error(f"Error processing message: {e}")


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logger.info("Connected to MQTT broker")
        client.subscribe("sensors/#", qos=1)
    else:
        logger.error(f"Failed to connect, return code {rc}")


def on_disconnect(client, userdata, rc):
    if rc != 0:
        logger.warning(f"Unexpected disconnection with code {rc}")


client = mqtt.Client(client_id="sensor_subscriber_01")
client.on_message = on_message
client.on_connect = on_connect
client.on_disconnect = on_disconnect

retry_count = 0
while retry_count < MAX_RETRIES:
    try:
        client.connect(BROKER_ADDRESS, BROKER_PORT, keepalive=60)
        logger.info(f"Connection attempt {retry_count + 1} successful")
        break
    except Exception as e:
        retry_count += 1
        logger.error(f"Connection attempt {retry_count} failed: {e}")
        if retry_count < MAX_RETRIES:
            time.sleep(RECONNECT_DELAY)
        else:
            logger.error("Max retries reached. Exiting.")
            exit(1)

try:
    client.loop_forever()
except KeyboardInterrupt:
    logger.info("Subscriber shutting down gracefully")
    client.disconnect()
    mongo_client.close()
