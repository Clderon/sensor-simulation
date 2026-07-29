import json
import logging
import time
import os
from datetime import datetime

import paho.mqtt.client as mqtt
from data_generator import get_all_nodes_data, generator

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

BROKER_ADDRESS = "sensor-simulation-broker-1"
BROKER_PORT = 2883
RECONNECT_DELAY = 5
MAX_RETRIES = 10


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logger.info("✓ Connected to MQTT broker")
    else:
        logger.error(f"✗ Failed to connect, return code {rc}")


def on_disconnect(client, userdata, rc):
    if rc != 0:
        logger.warning(f"Unexpected disconnection: {rc}")


def on_publish(client, userdata, mid):
    logger.debug(f"Message {mid} published")


def check_and_apply_fire_event():
    """Lee fire_event.json si existe y lo aplica al generator"""
    fire_event_file = "/tmp/fire_events/fire_event.json"
    try:
        if os.path.exists(fire_event_file):
            with open(fire_event_file, "r") as f:
                fire_data = json.load(f)
                node_id = fire_data.get("node_id")
                start_time = fire_data.get("start_time")
                duration = fire_data.get("duration")

                if node_id and start_time and duration:
                    # Chequear si el evento aún es válido
                    elapsed = time.time() - start_time
                    if elapsed < duration:
                        generator.initiate_fire_event(node_id, duration - int(elapsed))
                        logger.info(f"✓ Applied fire event to Node {node_id} (remaining: {duration - int(elapsed)}s)")
                    else:
                        # Evento expirado, borrar archivo
                        os.remove(fire_event_file)
                        logger.info("Fire event expired, removed")
    except Exception as e:
        logger.error(f"Error checking fire event: {e}")


client = mqtt.Client(client_id="sensor_publisher_01")
client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.on_publish = on_publish

retry_count = 0
while retry_count < MAX_RETRIES:
    try:
        client.connect(BROKER_ADDRESS, BROKER_PORT, keepalive=60)
        logger.info(f"✓ Connection attempt {retry_count + 1} successful")
        break
    except Exception as e:
        retry_count += 1
        logger.error(f"✗ Connection attempt {retry_count}: {e}")
        if retry_count < MAX_RETRIES:
            time.sleep(RECONNECT_DELAY)
        else:
            logger.error("Max retries reached. Exiting.")
            exit(1)

client.loop_start()

try:
    while True:
        # Chequear si hay evento de fuego activo
        check_and_apply_fire_event()

        # Generar datos para los 6 nodos
        all_nodes_data = get_all_nodes_data()

        # Publicar cada nodo
        for node_data in all_nodes_data:
            node_id = node_data.get("node_id")

            try:
                result = client.publish(
                    f"sensors/node/{node_id}",
                    json.dumps(node_data),
                    qos=1
                )

                if result.rc == mqtt.MQTT_ERR_SUCCESS:
                    temp = node_data.get("dht22", {}).get("temperatura_c")
                    co2 = node_data.get("mq135", {}).get("porcentaje")
                    gas = node_data.get("estado", {}).get("nivel_riesgo")
                    logger.info(f"✓ Nodo {node_id}: Temp {temp}°C, CO2 {co2}%, Risk {gas}")
                else:
                    logger.error(f"✗ Nodo {node_id} failed: {mqtt.error_string(result.rc)}")
            except Exception as e:
                logger.error(f"✗ Error publishing Nodo {node_id}: {e}")

        time.sleep(5)

except KeyboardInterrupt:
    logger.info("Publisher shutting down...")
    client.loop_stop()
    client.disconnect()
