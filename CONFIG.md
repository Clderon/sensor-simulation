# Configuration Guide

## Environment Configuration

### Publisher Service Configuration

**File:** `sensor_publisher/publisher.py`

```python
# MQTT Connection
BROKER_ADDRESS = "sensor-simulation-broker-1"  # Container name in Docker
BROKER_PORT = 2883                             # Port number
RECONNECT_DELAY = 5                            # Seconds between reconnect attempts
MAX_RETRIES = 10                               # Maximum reconnection attempts

# Sensor Configuration
sensors = [
    {"sensor_id": "temperature_sensor_01", "topic": "sensors/temperature"}
]

# Temperature Range (Celsius)
# get_temperature_value() returns: random.uniform(15, 45)

# Publishing Interval
time.sleep(10)  # Publish every 10 seconds
```

### Subscriber Service Configuration

**File:** `sensor_subscriber/subscriber.py`

```python
# MQTT Connection
BROKER_ADDRESS = "sensor-simulation-broker-1"
BROKER_PORT = 2883
RECONNECT_DELAY = 5
MAX_RETRIES = 10

# MongoDB Configuration
MONGO_URI = "mongodb://sensor-simulation-mongodb-1/sensor_data"
# Database: sensor_data
# Collections:
#   - readings (raw sensor data)
#   - alerts (filtered high temperature alerts)

# Redis Configuration
REDIS_HOST = "redis"                # Container name in Docker
REDIS_PORT = 6379
# Cache keys: {sensor_id} (e.g., "temperature_sensor_01")
# Stored values: Latest 10 readings as JSON strings

# Alert Configuration
TEMPERATURE_ALERT_THRESHOLD = 35.0  # Celsius
# If temp > 35°C: alert = true
```

### FastAPI Service Configuration

**File:** `fastapi_app/main.py`

```python
# Server Configuration
HOST = "0.0.0.0"
PORT = 80

# Database Configuration
MONGO_URI = "mongodb://sensor-simulation-mongodb-1/sensor_data"
REDIS_HOST = "redis"
REDIS_PORT = 6379

# Default Time Range for Queries
DEFAULT_LOOKBACK = 1  # hour

# API Documentation
title="Sensor Simulation API"
description="REST API for sensor readings and alert management"
version="1.0.0"
```

### SOAP Service Configuration

**File:** `soap_service/soap_service.py`

```python
# Server Configuration
HOST = "0.0.0.0"
PORT = 8001

# Database Configuration
MONGO_URI = "mongodb://sensor-simulation-mongodb-1/sensor_data"

# SOAP Configuration
SERVICE_NAMESPACE = 'sensor.simulation.soap.service'
PROTOCOL = 'SOAP 1.1'
WSDL_LOCATION = "http://localhost:8001/?wsdl"

# Alert Configuration
TEMPERATURE_ALERT_THRESHOLD = 35.0  # Celsius (must match subscriber)
```

---

## Docker Compose Configuration

**File:** `docker-compose.yml`

### Service Ports

```yaml
broker:
  ports:
    - "2883:2883"         # MQTT

mongodb:
  ports:
    - "27017:27017"       # MongoDB

redis:
  ports:
    - "6379:6379"         # Redis

fastapi-app:
  ports:
    - "8000:80"           # REST API

soap-service:
  ports:
    - "8001:8001"         # SOAP Service
```

### Container Names

- `sensor-simulation-broker-1`
- `sensor-simulation-publisher-1`
- `sensor-simulation-subscriber-1`
- `sensor-simulation-mongodb-1`
- `sensor-simulation-redis-1`
- `sensor-simulation-fastapi-1`
- `sensor-simulation-soap-1`

### Network

- Network Name: `sensor-simulation_my_network`
- Driver: `bridge`
- Type: Custom isolated network

### Volumes

- `mongo_data`: MongoDB data persistence
- `redis_data`: Redis data persistence

---

## Advanced Configuration

### Custom Temperature Range

To change the temperature simulation range:

**File:** `sensor_publisher/publisher.py`

```python
def get_temperature_value():
    # Change these values:
    return str(round(random.uniform(15, 45), 2))
    #                           ↑   ↑
    #                        MIN  MAX (Celsius)
```

### Custom Alert Threshold

To change the alert threshold, modify in BOTH services:

**File:** `sensor_subscriber/subscriber.py`
```python
TEMPERATURE_ALERT_THRESHOLD = 35.0  # Change this value
```

**File:** `soap_service/soap_service.py`
```python
TEMPERATURE_ALERT_THRESHOLD = 35.0  # Keep in sync!
```

### Custom Publishing Interval

**File:** `sensor_publisher/publisher.py`

```python
while True:
    for sensor in sensors:
        # ... publish logic
    time.sleep(10)  # Change this value (seconds)
```

### Enable MQTT Persistence

**File:** `mosquitto/mosquitto.conf`

```
persistence true
persistence_location /mosquitto/data/
```

---

## Database Connection Strings

### MongoDB

**Development:**
```
mongodb://sensor-simulation-mongodb-1/sensor_data
```

**Production (with auth):**
```
mongodb://username:password@mongo.example.com:27017/sensor_data?authSource=admin&retryWrites=true
```

### Redis

**Development:**
```
redis://sensor-simulation-redis-1:6379/0
```

**Production (with auth):**
```
redis://:password@redis.example.com:6379/0
```

---

## Logging Configuration

### Log Levels

```python
import logging

logging.basicConfig(
    level=logging.INFO,  # Options: DEBUG, INFO, WARNING, ERROR, CRITICAL
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
```

### View Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f sensor-subscriber

# Last 100 lines
docker-compose logs --tail=100 sensor-publisher

# With timestamps
docker-compose logs --timestamps
```

---

## Performance Tuning

### MongoDB Optimization

```javascript
// Create indexes for faster queries
db.readings.createIndex({ "sensor_id": 1, "timestamp": -1 })
db.readings.createIndex({ "timestamp": 1 })
db.readings.createIndex({ "alert": 1 })

db.alerts.createIndex({ "sensor_id": 1, "timestamp": -1 })
db.alerts.createIndex({ "timestamp": 1 })
```

### Redis Optimization

```bash
# Monitor Redis performance
docker exec sensor-simulation-redis-1 redis-cli INFO stats

# Memory optimization
docker exec sensor-simulation-redis-1 redis-cli CONFIG GET maxmemory
```

### MQTT Optimization

Adjust in `mosquitto/mosquitto.conf`:
```
# Message queue size
max_queued_messages 1000

# Keep alive interval
keepalive_interval 60

# Max connections
max_connections -1
```

---

## Health Checks

### MQTT Broker
```bash
docker exec sensor-simulation-broker-1 nc -z localhost 2883 && echo "OK" || echo "FAIL"
```

### MongoDB
```bash
docker exec sensor-simulation-mongodb-1 mongosh --eval "db.adminCommand('ping')"
```

### Redis
```bash
docker exec sensor-simulation-redis-1 redis-cli ping
```

### REST API
```bash
curl http://localhost:8000/health
```

### SOAP Service
```bash
curl http://localhost:8001/?wsdl
```

---

## Environment Variables (Future Enhancement)

Recommended for production:

```bash
# .env file
MQTT_BROKER=sensor-simulation-broker-1
MQTT_PORT=2883
MONGO_URI=mongodb://sensor-simulation-mongodb-1/sensor_data
REDIS_HOST=redis
REDIS_PORT=6379
ALERT_THRESHOLD=35.0
LOG_LEVEL=INFO
FASTAPI_HOST=0.0.0.0
FASTAPI_PORT=80
SOAP_HOST=0.0.0.0
SOAP_PORT=8001
```

Load in Python:
```python
from dotenv import load_dotenv
import os

load_dotenv()
MQTT_BROKER = os.getenv('MQTT_BROKER', 'localhost')
```

---

## Troubleshooting Configuration

### Services can't communicate

**Issue:** Services in different containers can't reach each other

**Solution:** Ensure all services are on the same network:
```yaml
networks:
  my_network:
    driver: bridge
```

### Port conflicts

**Issue:** Port already in use error

**Solution:** Change port in docker-compose.yml:
```yaml
ports:
  - "2884:2883"  # Map to different host port
```

### Memory issues

**Issue:** Service out of memory

**Solution:** Limit container memory in docker-compose.yml:
```yaml
services:
  mongodb:
    mem_limit: 1gb
```

---

## Configuration Validation Checklist

- [ ] All container names are consistent
- [ ] Network name matches across all services
- [ ] Database URIs use correct container names
- [ ] Ports are not conflicting
- [ ] Environment variables are set correctly
- [ ] Volume mounts are properly defined
- [ ] Alert threshold is consistent across services
- [ ] Logging level is appropriate
- [ ] Dependencies are in correct order

---

**Last Updated:** January 2024  
**Configuration Version:** 1.0.0
