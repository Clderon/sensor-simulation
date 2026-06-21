import json
import logging
import random
import time
import os
import requests
from datetime import datetime

import paho.mqtt.client as mqtt

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

BROKER_ADDRESS = "sensor-simulation-broker-1"
BROKER_PORT = 2883
RECONNECT_DELAY = 5
MAX_RETRIES = 10
TEMPERATURE_ALERT_THRESHOLD = 35.0

LOCATION_ID = "TORRE_A"
TINGO_MARIA_LAT = -9.3161
TINGO_MARIA_LON = -75.9881

# OpenWeatherMap API (desde .env)
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
WEATHER_CITY = os.getenv("WEATHER_CITY", "Lima,PE")
OPENWEATHER_URL = f"https://api.openweathermap.org/data/2.5/weather?q={WEATHER_CITY}&units=metric&appid={OPENWEATHER_API_KEY}"
WEATHER_CACHE = {"data": None, "timestamp": None}

# Brownian Motion - Estado de valores anteriores
BROWNIAN_STATE = {
    "mq2_raw": 500,
    "mq135_raw": 500,
    "ky026_ao": 200
}

if not OPENWEATHER_API_KEY:
    logger.error("ERROR: OPENWEATHER_API_KEY no configurada en .env")
    exit(1)


def brownian_motion(previous_value, step_size=50, min_val=0, max_val=4095):
    """Brownian Motion - Evolución gradual de valores (no saltos aleatorios)"""
    # Cambio pequeño aleatorio
    drift = random.gauss(0, step_size)
    new_value = previous_value + drift

    # Mantener dentro de rango [min_val, max_val]
    return max(min_val, min(max_val, new_value))


def get_real_weather():
    """Obtiene datos meteorológicos reales de OpenWeatherMap (con caché cada 5 min)"""
    try:
        now = time.time()
        # Actualizar cada 5 minutos (300 segundos)
        if WEATHER_CACHE["data"] is None or (now - WEATHER_CACHE["timestamp"]) > 300:
            response = requests.get(OPENWEATHER_URL.format(OPENWEATHER_API_KEY), timeout=5)
            if response.status_code == 200:
                data = response.json()
                WEATHER_CACHE["data"] = {
                    "temp": data["main"]["temp"],
                    "humidity": data["main"]["humidity"],
                    "wind_speed": data["wind"]["speed"],
                    "pressure": data["main"]["pressure"]
                }
                WEATHER_CACHE["timestamp"] = now
                logger.info(f"✓ Datos OpenWeatherMap obtenidos: {WEATHER_CACHE['data']['temp']}°C")
            else:
                logger.warning(f"Error API OpenWeatherMap: {response.status_code}")

        return WEATHER_CACHE["data"] if WEATHER_CACHE["data"] else {
            "temp": 25.0,
            "humidity": 70.0,
            "wind_speed": 3.0,
            "pressure": 1013
        }
    except Exception as e:
        logger.warning(f"No se pudo obtener datos reales, usando defaults: {e}")
        return {
            "temp": 25.0,
            "humidity": 70.0,
            "wind_speed": 3.0,
            "pressure": 1013
        }


def generate_sensor_reading():
    """Genera lectura completa de sensores ESP32 con todos los campos enriquecidos"""

    # Obtener datos reales de OpenWeatherMap
    weather = get_real_weather()

    # Datos DHT22 (temperatura y humedad) - REALES de Lima + pequeña variación
    temperatura_base = weather["temp"]
    humedad_base = weather["humidity"]

    temperatura_c = round(temperatura_base + random.gauss(0, 0.5), 2)  # Variación ±0.5°C
    humedad_pct = round(humedad_base + random.gauss(0, 2), 1)  # Variación ±2%

    # Datos MQ2 (gas combustible) - Brownian Motion
    mq2_raw = int(brownian_motion(BROWNIAN_STATE["mq2_raw"], step_size=40))
    BROWNIAN_STATE["mq2_raw"] = mq2_raw
    mq2_pct = round((mq2_raw / 4095) * 100)

    # Datos MQ135 (calidad del aire) - Brownian Motion
    mq135_raw = int(brownian_motion(BROWNIAN_STATE["mq135_raw"], step_size=35))
    BROWNIAN_STATE["mq135_raw"] = mq135_raw
    mq135_pct = round((mq135_raw / 4095) * 100)

    # Datos KY026 (detector de llama) - Brownian Motion
    ky026_ao = int(brownian_motion(BROWNIAN_STATE["ky026_ao"], step_size=20, max_val=1024))
    BROWNIAN_STATE["ky026_ao"] = ky026_ao
    ky026_llama = ky026_ao > 800  # Llama detectada si valor muy alto

    # Lógica de alertas
    alerta_temp = temperatura_c > TEMPERATURE_ALERT_THRESHOLD
    alerta_humedad = humedad_pct < 30
    alerta_gas = mq2_pct > 50 or mq135_pct > 80
    alerta_critica = ky026_llama or (alerta_gas and (alerta_temp or alerta_humedad))

    # Nivel de riesgo
    if alerta_critica:
        nivel_riesgo = "CRITICO"
    elif alerta_gas or alerta_temp:
        nivel_riesgo = "ALERTA"
    elif alerta_humedad:
        nivel_riesgo = "PRECAUCION"
    else:
        nivel_riesgo = "NORMAL"

    # Meteorología - REAL de OpenWeatherMap + variación pequeña
    viento = round(weather["wind_speed"] + random.gauss(0, 0.2), 2)  # Variación ±0.2 m/s
    presion = round(weather["pressure"] + random.uniform(-0.5, 0.5), 1)  # Variación ±0.5 hPa

    # Timestamp
    timestamp_iso = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

    # Estructura completa del sensor
    return {
        "dispositivo_id": "ESP32-thing",
        "ubicacion_id": LOCATION_ID,
        "coordenadas": {
            "lat": TINGO_MARIA_LAT,
            "lon": TINGO_MARIA_LON
        },
        "timestamp": timestamp_iso,
        "dht22": {
            "temperatura_c": temperatura_c,
            "humedad_pct": humedad_pct,
            "sensor_ok": True
        },
        "mq2": {
            "valor_raw": mq2_raw,
            "porcentaje": mq2_pct,
            "alerta": alerta_gas
        },
        "mq135": {
            "valor_raw": mq135_raw,
            "porcentaje": mq135_pct,
            "alerta": alerta_gas
        },
        "ky026": {
            "valor_ao": ky026_ao,
            "llama_do": ky026_llama,
            "alerta": ky026_llama
        },
        "estado": {
            "nivel_riesgo": nivel_riesgo,
            "alerta_temperatura": alerta_temp,
            "alerta_humedad": alerta_humedad,
            "alerta_gas": alerta_gas,
            "alerta_llama": ky026_llama,
            "alerta_critica": alerta_critica
        },
        "meteorologia": {
            "viento_velocidad_ms": viento,
            "presion_hpa": presion,
            "origen": "OpenWeatherMap-Lima"
        },
        "fuente": "ESP32-simulador"
    }


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logger.info("Connected to MQTT broker successfully")
    else:
        logger.error(f"Failed to connect to broker, return code {rc}")


def on_disconnect(client, userdata, rc):
    if rc != 0:
        logger.warning(f"Unexpected disconnection with code {rc}")


def on_publish(client, userdata, mid):
    logger.debug(f"Message {mid} published successfully")


def on_log(client, userdata, level, buf):
    logger.debug(f"MQTT Log: {buf}")


client = mqtt.Client(client_id="sensor_publisher_01")
client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.on_publish = on_publish
client.on_log = on_log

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

client.loop_start()

try:
    while True:
        # Generar lectura completa del sensor
        payload = generate_sensor_reading()

        try:
            result = client.publish(
                "sensors/esp32",
                json.dumps(payload),
                qos=1
            )
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.info(f"Published ESP32 reading - Temp: {payload['dht22']['temperatura_c']}°C, Risk: {payload['estado']['nivel_riesgo']}")
            else:
                logger.error(f"Failed to publish: {mqtt.error_string(result.rc)}")
        except Exception as e:
            logger.error(f"Error publishing message: {e}")

        time.sleep(5)
except KeyboardInterrupt:
    logger.info("Publisher shutting down gracefully")
    client.loop_stop()
    client.disconnect()
