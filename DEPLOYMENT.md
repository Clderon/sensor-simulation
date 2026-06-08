# Deployment Guide

## Quick Start (5 minutes)

### Prerequisites
```bash
# Check Docker version (3.8+)
docker --version
docker-compose --version

# Ensure ports are available
# 2883 (MQTT), 6379 (Redis), 8000 (REST API), 8001 (SOAP), 27017 (MongoDB)
```

### One-Command Start
```bash
cd /path/to/sensor-simulation
docker-compose up -d
```

### Verify Services
```bash
# Check all services running
docker-compose ps

# Expected output:
# NAME                              STATUS
# sensor-simulation-broker-1        Up 2m
# sensor-simulation-mongodb-1       Up 2m
# sensor-simulation-redis-1         Up 2m
# sensor-simulation-publisher-1     Up 2m
# sensor-simulation-subscriber-1    Up 2m
# sensor-simulation-fastapi-1       Up 2m
# sensor-simulation-soap-1          Up 2m
```

### Test System
```bash
# Health check
curl http://localhost:8000/health

# View API docs
open http://localhost:8000/docs
# or
firefox http://localhost:8000/docs

# Check SOAP WSDL
curl http://localhost:8001/?wsdl
```

---

## Detailed Deployment Steps

### Step 1: Prepare Environment

```bash
# Clone repository
git clone <repository-url>
cd sensor-simulation

# Verify directory structure
ls -la
# Should show:
# README.md
# docker-compose.yml
# sensor_publisher/
# sensor_subscriber/
# fastapi_app/
# soap_service/
# tests/
# mosquitto/
# CONFIG.md
# TECHNICAL_SPECS.md
```

### Step 2: Build Docker Images

```bash
# Build all images
docker-compose build

# Or rebuild specific service
docker-compose build sensor-publisher

# Verify images
docker images | grep sensor-simulation
```

### Step 3: Start Services

```bash
# Start in background
docker-compose up -d

# Or start with logs (foreground)
docker-compose up

# To detach: Press Ctrl+C after all services start
```

### Step 4: Wait for Services

```bash
# Check service readiness
docker-compose logs

# Wait for messages like:
# sensor-publisher: Connected to MQTT broker successfully
# subscriber: MongoDB connection successful
# fastapi: Uvicorn running on http://0.0.0.0:80
# soap: SOAP Service started on http://0.0.0.0:8001
```

### Step 5: Validate Health

```bash
# REST API health
curl -s http://localhost:8000/health | jq

# Expected response:
# {
#   "status": "healthy",
#   "timestamp": "2024-01-15T10:30:00Z"
# }

# Sensor readings (should have data after 30 seconds)
curl -s http://localhost:8000/sensor_readings | jq '.count'

# SOAP WSDL availability
curl -s http://localhost:8001/?wsdl | head -20
```

---

## Service-by-Service Verification

### 1. MQTT Broker

```bash
# Check broker is listening
nc -zv localhost 2883
# Output: Connection to localhost port 2883 [tcp/*] succeeded!

# View broker logs
docker-compose logs sensor-simulation-broker-1 | head -20
```

### 2. Publisher Service

```bash
# Check publisher logs
docker-compose logs sensor-simulation-publisher-1

# Expected output:
# Connected to MQTT broker successfully
# Published to sensors/temperature: {"sensor_id": "...", "value": "28.45", ...}

# Verify it's continuously publishing
docker-compose logs sensor-simulation-publisher-1 -f --tail=5

# Count published messages (every 10 seconds)
for i in {1..6}; do
  echo "Check $i:"
  docker-compose logs sensor-simulation-publisher-1 --tail=1
  sleep 10
done
```

### 3. Subscriber Service

```bash
# Check subscriber logs
docker-compose logs sensor-simulation-subscriber-1

# Expected output:
# MongoDB connection successful
# Redis connection successful
# Connected to MQTT broker
# Reading from temperature_sensor_01: 28.45°C (Normal)
# ALERT: Temperature 38.50°C exceeds threshold 35°C

# View real-time logs
docker-compose logs -f sensor-simulation-subscriber-1
```

### 4. MongoDB

```bash
# Connect to MongoDB
docker exec -it sensor-simulation-mongodb-1 mongosh

# Inside MongoDB shell:
use sensor_data
db.readings.countDocuments()     # Should be increasing
db.alerts.countDocuments()       # Should be increasing if temps > 35°C
db.readings.findOne()            # View sample document
db.alerts.findOne()              # View sample alert

# Exit
exit
```

### 5. Redis

```bash
# Connect to Redis
docker exec -it sensor-simulation-redis-1 redis-cli

# Inside Redis CLI:
KEYS *                           # Should see sensor IDs
LLEN temperature_sensor_01       # Length of cache list
LRANGE temperature_sensor_01 0 9 # View latest 10 readings

# Exit
EXIT
```

### 6. FastAPI REST API

```bash
# Test endpoints
echo "Health:"
curl -s http://localhost:8000/health | jq

echo "\nSensor Readings:"
curl -s http://localhost:8000/sensor_readings | jq '.count'

echo "\nLatest Readings:"
curl -s http://localhost:8000/latest_readings/temperature_sensor_01 | jq '.count'

echo "\nAlerts:"
curl -s http://localhost:8000/alerts | jq '.alert_count'

echo "\nStatistics:"
curl -s http://localhost:8000/stats | jq '.statistics'
```

### 7. SOAP Service

```bash
# Get WSDL
curl -s http://localhost:8001/?wsdl | head -30

# Test RegisterAlert operation via curl
curl -X POST http://localhost:8001 \
  -H "Content-Type: text/xml" \
  --data '<?xml version="1.0"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" 
  xmlns:sen="sensor.simulation.soap.service">
  <soapenv:Body>
    <sen:RegisterAlert>
      <sen:sensor_id>temperature_sensor_01</sen:sensor_id>
      <sen:temperature>38.5</sen:temperature>
      <sen:timestamp>2024-01-15T10:30:00Z</sen:timestamp>
    </sen:RegisterAlert>
  </soapenv:Body>
</soapenv:Envelope>'
```

---

## Running Integration Tests

### Option 1: Python Tests

```bash
# Install test dependencies
pip install -r tests/requirements.txt

# Run tests
python tests/test_integration.py

# Expected output:
# ============================================================
# SENSOR SIMULATION - INTEGRATION TESTS
# ============================================================
# 
# [1] REST API Tests
# ────────────────────────────────────────────────────────
# ✓ Health check passed
# ✓ Sensor readings endpoint: 42 readings retrieved
# ...
# 
# TEST EXECUTION COMPLETED
# ============================================================
```

### Option 2: Bash Tests

```bash
# Create test script
cat > test_system.sh << 'EOF'
#!/bin/bash

echo "Testing Sensor Simulation System..."
echo ""

# Health check
echo "1. Health Check:"
curl -s http://localhost:8000/health | jq .

# Readings count
echo "2. Readings Count:"
curl -s http://localhost:8000/sensor_readings | jq '.count'

# Alerts count
echo "3. Alerts Count:"
curl -s http://localhost:8000/alerts | jq '.alert_count'

# Statistics
echo "4. Statistics:"
curl -s http://localhost:8000/stats | jq '.statistics'

echo "Test completed!"
EOF

chmod +x test_system.sh
./test_system.sh
```

---

## Monitoring & Logs

### Real-time Monitoring

```bash
# Monitor all services
docker-compose logs -f

# Monitor specific service
docker-compose logs -f sensor-publisher

# Monitor with timestamps
docker-compose logs -f --timestamps

# Last 50 lines
docker-compose logs --tail=50
```

### Log Analysis

```bash
# Find errors
docker-compose logs | grep -i error

# Count alert messages
docker-compose logs | grep -i "ALERT" | wc -l

# View warnings
docker-compose logs | grep -i "WARNING"

# Extract metrics
docker-compose logs | grep "Reading from" | wc -l  # Total readings processed
```

### System Metrics

```bash
# Docker resource usage
docker-compose stats

# Specific container
docker stats sensor-simulation-mongodb-1 --no-stream

# CPU and Memory
docker-compose stats --no-stream
```

---

## Stopping & Cleanup

### Stop Services (Keep Data)

```bash
# Stop all services
docker-compose stop

# Verify stopped
docker-compose ps

# Restart later
docker-compose start
```

### Full Cleanup (Remove Data)

```bash
# Stop and remove containers
docker-compose down

# Also remove volumes (DATA LOSS!)
docker-compose down -v

# Remove all images
docker-compose down --rmi all
```

### Selective Cleanup

```bash
# Stop specific service
docker-compose stop fastapi-app

# Remove specific container
docker-compose rm -f sensor-publisher

# Restart specific service
docker-compose up -d fastapi-app
```

---

## Troubleshooting

### Symptom: Services stuck in "Starting" state

**Diagnosis:**
```bash
docker-compose logs
# Look for connection timeout errors
```

**Solution:**
```bash
# Increase startup timeout
docker-compose up -d --timeout 30

# Or restart
docker-compose restart
```

### Symptom: "Port already in use"

**Solution:**
```bash
# Find which process uses port 8000
lsof -i :8000

# Kill it
kill -9 <PID>

# Or change docker-compose.yml port mapping
# ports: ["8000:80"] → ["8001:80"]
```

### Symptom: MongoDB connection refused

**Diagnosis:**
```bash
docker-compose logs sensor-simulation-mongodb-1
docker-compose logs sensor-simulation-subscriber-1
```

**Solution:**
```bash
# Restart MongoDB
docker-compose restart mongodb

# Wait 10 seconds for initialization
sleep 10

# Restart services dependent on MongoDB
docker-compose restart sensor-subscriber fastapi-app soap-service
```

### Symptom: No data appearing in endpoints

**Diagnosis:**
```bash
# Check if publisher is running
docker-compose logs sensor-simulation-publisher-1

# Check if subscriber is processing
docker-compose logs sensor-simulation-subscriber-1 | grep "Reading from"

# Check MongoDB
docker exec sensor-simulation-mongodb-1 mongosh --eval "db.sensor_data.readings.countDocuments()"
```

**Solution:**
```bash
# Wait 30+ seconds for publisher to generate data
# Check again
curl -s http://localhost:8000/sensor_readings | jq '.count'
```

### Symptom: High memory usage

**Solution:**
```bash
# Check which container
docker-compose stats

# Restart problematic container
docker-compose restart <container-name>

# Or scale down (remove some containers if running multiple)
```

---

## Performance Tuning

### Increase Message Publishing Rate

```bash
# Edit sensor_publisher/publisher.py
# Change: time.sleep(10)
# To:    time.sleep(5)    # Every 5 seconds

# Rebuild and restart
docker-compose build sensor-publisher
docker-compose up -d sensor-publisher
```

### Optimize MongoDB Queries

```bash
# Create indexes in MongoDB
docker exec sensor-simulation-mongodb-1 mongosh << 'EOF'
use sensor_data
db.readings.createIndex({ "sensor_id": 1, "timestamp": -1 })
db.readings.createIndex({ "timestamp": 1 })
db.readings.createIndex({ "alert": 1 })
db.alerts.createIndex({ "sensor_id": 1, "timestamp": -1 })
db.alerts.createIndex({ "timestamp": 1 })
EOF
```

### Redis Memory Management

```bash
# Check Redis memory
docker exec sensor-simulation-redis-1 redis-cli INFO memory

# Set max memory policy
docker exec sensor-simulation-redis-1 redis-cli CONFIG SET maxmemory-policy allkeys-lru

# Monitor in real-time
docker exec sensor-simulation-redis-1 redis-cli --stat
```

---

## Backup & Recovery

### Backup MongoDB

```bash
# Create backup
docker exec sensor-simulation-mongodb-1 mongodump \
  --out /tmp/backup

# Copy to host
docker cp sensor-simulation-mongodb-1:/tmp/backup ./backup

# Verify backup
ls -la backup/sensor_data/
```

### Backup Redis

```bash
# Create snapshot
docker exec sensor-simulation-redis-1 redis-cli BGSAVE

# Get backup file
docker exec sensor-simulation-redis-1 redis-cli LASTSAVE
```

### Restore MongoDB

```bash
# Stop services
docker-compose stop

# Restore from backup
docker cp ./backup sensor-simulation-mongodb-1:/tmp/backup

docker exec sensor-simulation-mongodb-1 mongorestore /tmp/backup

# Restart
docker-compose start
```

---

## Production Deployment Checklist

- [ ] All environment variables configured
- [ ] Docker images tested locally
- [ ] Health checks passing
- [ ] Logs configured and rotating
- [ ] Backup strategy documented
- [ ] Monitoring/alerting set up
- [ ] Load balancer configured (if needed)
- [ ] SSL/TLS certificates installed
- [ ] Authentication enabled (if required)
- [ ] Disaster recovery plan documented
- [ ] 10-minute stability test passed
- [ ] Integration tests passing

---

## Version Control

```bash
# Check deployment status
git status

# Tag deployment
git tag -a v1.0.0-prod -m "Production deployment"

# View tags
git tag -l

# Push to repository
git push origin v1.0.0-prod
```

---

## Support & Documentation

- **Configuration:** See `CONFIG.md`
- **Technical Details:** See `TECHNICAL_SPECS.md`
- **API Documentation:** http://localhost:8000/docs
- **SOAP WSDL:** http://localhost:8001/?wsdl

---

**Deployment Version:** 1.0.0  
**Last Updated:** January 2024  
**Status:** ✅ Production Ready
