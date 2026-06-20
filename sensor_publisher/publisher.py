import json
import logging
import random
import time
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


def generate_sensor_reading():
    """Genera lectura completa de sensores ESP32 con todos los campos enriquecidos"""

    # Datos DHT22 (temperatura y humedad)
    temperatura_c = round(random.uniform(15, 45) + random.gauss(0, 1), 2)
    humedad_pct = round(random.uniform(40, 80) + random.gauss(0, 2), 1)

    # Datos MQ2 (gas combustible)
    mq2_raw = random.randint(0, 4095)
    mq2_pct = round((mq2_raw / 4095) * 100)

    # Datos MQ135 (calidad del aire)
    mq135_raw = random.randint(0, 4095)
    mq135_pct = round((mq135_raw / 4095) * 100)

    # Datos KY026 (detector de llama)
    ky026_llama = random.random() < 0.05  # 5% probabilidad
    ky026_ao = random.randint(0, 4095) if ky026_llama else random.randint(0, 500)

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

    # Meteorología simulada
    hour = datetime.utcnow().hour
    viento = round(2.5 + (hour % 12) / 10 + random.uniform(-0.5, 0.5), 2)
    presion = round(1013 + random.uniform(-2, 2), 1)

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
            "origen": "simulado"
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
