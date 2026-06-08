import json
import logging
import random
import time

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

sensors = [
    {"sensor_id": "temperature_sensor_01", "topic": "sensors/temperature"}
]


def get_temperature_value():
    return str(round(random.uniform(15, 45), 2))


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
        for sensor in sensors:
            payload = {
                "sensor_id": sensor["sensor_id"],
                "value": get_temperature_value(),
                "unit": "Celsius",
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ")
            }
            try:
                result = client.publish(
                    sensor["topic"],
                    json.dumps(payload),
                    qos=1
                )
                if result.rc == mqtt.MQTT_ERR_SUCCESS:
                    logger.info(f"Published to {sensor['topic']}: {payload}")
                else:
                    logger.error(f"Failed to publish: {mqtt.error_string(result.rc)}")
            except Exception as e:
                logger.error(f"Error publishing message: {e}")
        time.sleep(10)
except KeyboardInterrupt:
    logger.info("Publisher shutting down gracefully")
    client.loop_stop()
    client.disconnect()
