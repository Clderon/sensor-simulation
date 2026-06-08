import json
import logging
import time

import paho.mqtt.client as mqtt
from pymongo import MongoClient, errors
from redis import StrictRedis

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

try:
    mongo_client = MongoClient("mongodb://sensor-simulation-mongodb-1/sensor_data", serverSelectionTimeoutMS=5000)
    mongo_client.server_info()
    db = mongo_client["sensor_data"]
    readings_collection = db["readings"]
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

        temp_value = float(payload.get("value", 0))
        is_alert = classify_alert(temp_value)

        payload["alert"] = is_alert
        payload["alert_threshold"] = TEMPERATURE_ALERT_THRESHOLD
        payload["processed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")

        result = readings_collection.insert_one(payload)
        payload["_id"] = str(result.inserted_id)

        sensor_id = payload["sensor_id"]
        redis_client.lpush(sensor_id, json.dumps(payload))
        redis_client.ltrim(sensor_id, 0, 9)

        if is_alert:
            alert_doc = {
                "sensor_id": sensor_id,
                "temperature": temp_value,
                "threshold": TEMPERATURE_ALERT_THRESHOLD,
                "timestamp": payload.get("timestamp"),
                "reading_id": payload["_id"]
            }
            alerts_collection.insert_one(alert_doc)
            logger.warning(f"ALERT: Temperature {temp_value}°C exceeds threshold {TEMPERATURE_ALERT_THRESHOLD}°C from {sensor_id}")
        else:
            logger.info(f"Reading from {sensor_id}: {temp_value}°C (Normal)")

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
