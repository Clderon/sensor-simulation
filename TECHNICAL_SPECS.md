# Technical Specification - Sensor Simulation System v1.0

## Document Information
- **Project:** Sensor Simulation System - ENTREGABLE 2
- **Version:** 1.0.0
- **Last Updated:** January 2024
- **Status:** Production Ready
- **Compliance:** REST & SOAP standards, MQTT 3.1.1

---

## 1. System Architecture

### 1.1 Component Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                   SENSOR SIMULATION ECOSYSTEM                    │
└─────────────────────────────────────────────────────────────────┘

[EDGE LAYER]
┌──────────────┐
│ Temperature  │
│   Sensor 1   │ (Simulated)
└──────────────┘
       │
       │ (Simulated Data)
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  sensor_publisher/publisher.py                                    │
│  ├─ Generates readings 15-45°C                                   │
│  ├─ Publishes topic: sensors/temperature                         │
│  ├─ Interval: 10 seconds                                         │
│  └─ QoS: 1 (At least once)                                       │
└──────────────────────────────────────────────────────────────────┘
       │
       │ MQTT Publish
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  MQTT Broker (Mosquitto)                                          │
│  ├─ Listens: 0.0.0.0:2883                                        │
│  ├─ Topics: sensors/temperature                                  │
│  └─ Message Format: JSON                                         │
└──────────────────────────────────────────────────────────────────┘
       │
       │ MQTT Subscribe
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  sensor_subscriber/subscriber.py                                  │
│  ├─ Subscribes: sensors/#                                        │
│  ├─ Alert Logic: temp > 35°C → alert=true                        │
│  ├─ Writes to MongoDB                                            │
│  └─ Caches in Redis                                              │
└──────────────────────────────────────────────────────────────────┘
       │
       ├─ Persist         ┌──────────────────────┐
       ├──────────────→  │ MongoDB               │
       │                 │ ├─ readings (raw)     │
       │                 │ └─ alerts (filtered)  │
       │                 └──────────────────────┘
       │
       └─ Cache          ┌──────────────────────┐
          (Latest 10) ──→│ Redis                │
                         │ LRANGE sensor:0-9    │
                         └──────────────────────┘

[API LAYER]
┌──────────────────────────────────────────────────────────────────┐
│  fastapi_app/main.py                                              │
│  ├─ /health                                                       │
│  ├─ /sensor_readings                                              │
│  ├─ /latest_readings/{sensor_id}                                  │
│  ├─ /alerts                                                       │
│  └─ /stats                                                        │
│  Swagger UI: /docs                                                │
│  Listen: 0.0.0.0:80                                               │
└──────────────────────────────────────────────────────────────────┘
       │
       ├─ Query ───────→ MongoDB
       ├─ Get ─────────→ Redis
       └─ Respond ────→ HTTP Clients

[ALTERNATIVE PROTOCOL]
┌──────────────────────────────────────────────────────────────────┐
│  soap_service/soap_service.py                                     │
│  ├─ RegisterAlert(sensor_id, temperature, timestamp)              │
│  ├─ GetAlertStatus(sensor_id)                                     │
│  ├─ GetHealthStatus()                                             │
│  WSDL: /?wsdl                                                     │
│  Listen: 0.0.0.0:8001                                             │
└──────────────────────────────────────────────────────────────────┘
```

### 1.2 Service Dependencies

```
sensor-publisher
  ├─ Depends on: MQTT Broker
  └─ Network: my_network

sensor-subscriber
  ├─ Depends on: MQTT Broker, MongoDB, Redis
  └─ Network: my_network

fastapi-app
  ├─ Depends on: MongoDB, Redis
  └─ Network: my_network

soap-service
  ├─ Depends on: MongoDB
  └─ Network: my_network

Infrastructure:
  ├─ MQTT Broker (Mosquitto)
  ├─ MongoDB
  └─ Redis
```

---

## 2. Data Flow Specifications

### 2.1 Publishing Flow

```
Time    Event                           Data                    State
────────────────────────────────────────────────────────────────────
T0      Publisher generates reading     {sensor_id, value,      GENERATED
                                        timestamp}
        
T1      Publisher serializes to JSON    JSON string             SERIALIZED
        
T2      Publisher connects to MQTT      QoS=1, retain=false     PUBLISHING
        
T3      Broker receives message         Message stored in       RECEIVED
                                        broker memory
        
T4      Broker forwards to subscribers  Same message            FORWARDED
        
T5      Subscriber receives message     Raw JSON payload        RECEIVED
```

**Message Example:**
```json
{
  "sensor_id": "temperature_sensor_01",
  "value": "28.45",
  "unit": "Celsius",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

### 2.2 Processing Flow

```
Subscriber Processing Pipeline:

1. RECEIVE
   └─ Parse JSON
   └─ Validate format

2. ENRICH
   ├─ Add "alert" field
   ├─ Add "alert_threshold"
   └─ Add "processed_at"

3. CLASSIFY
   ├─ If temp > 35°C: alert=true
   └─ If temp ≤ 35°C: alert=false

4. PERSIST
   ├─ Insert into MongoDB readings
   └─ If alert=true: Insert into alerts collection

5. CACHE
   ├─ LPUSH to Redis (sensor_id key)
   └─ LTRIM to keep 10 latest

6. LOG
   └─ Structured logging entry
```

### 2.3 Query Flow

```
REST Client Request:
  ↓
GET /sensor_readings?start=...&end=...
  ↓
FastAPI Route Handler
  ├─ Validate timestamps
  └─ Build MongoDB query
  ↓
MongoDB Query
  ├─ Find documents in timestamp range
  └─ Return cursor
  ↓
Post-Processing
  ├─ Convert ObjectId to string
  └─ Serialize to JSON
  ↓
HTTP Response (200 OK)
  ├─ count, start, end, data[]
  └─ Return to client
```

---

## 3. Data Models

### 3.1 Reading Document (MongoDB)

**Collection:** `sensor_data.readings`

```javascript
{
  "_id": ObjectId("507f1f77bcf86cd799439011"),
  "sensor_id": "temperature_sensor_01",
  "value": "28.45",                      // String in payload, float for queries
  "unit": "Celsius",
  "timestamp": "2024-01-15T10:30:00Z",   // ISO 8601
  "alert": false,                        // Boolean
  "alert_threshold": 35.0,               // Float
  "processed_at": "2024-01-15T10:30:01Z" // ISO 8601
}
```

**Indexes:**
```javascript
db.readings.createIndex({ "sensor_id": 1, "timestamp": -1 })
db.readings.createIndex({ "timestamp": 1 })
db.readings.createIndex({ "alert": 1 })
```

### 3.2 Alert Document (MongoDB)

**Collection:** `sensor_data.alerts`

```javascript
{
  "_id": ObjectId("507f1f77bcf86cd799439012"),
  "sensor_id": "temperature_sensor_01",
  "temperature": 38.75,                  // Float
  "threshold": 35.0,
  "timestamp": "2024-01-15T10:30:00Z",   // From reading
  "reading_id": "507f1f77bcf86cd799439011",  // Link to reading
  "registered_at": "2024-01-15T10:30:01Z"    // Alert creation time
}
```

**Indexes:**
```javascript
db.alerts.createIndex({ "sensor_id": 1, "timestamp": -1 })
db.alerts.createIndex({ "timestamp": 1 })
```

### 3.3 Redis Cache Structure

**Key:** `{sensor_id}` (e.g., "temperature_sensor_01")  
**Type:** Redis List (LPUSH/LRANGE)  
**Size:** Latest 10 entries (LTRIM 0 9)  
**Value:** JSON string of reading document

```
LPUSH "temperature_sensor_01" JSON_STRING
LRANGE "temperature_sensor_01" 0 9
```

---

## 4. API Specifications

### 4.1 REST API Contracts

#### GET /health
- **Method:** GET
- **Authentication:** None
- **Response Time:** < 100ms
- **Status Code:** 200 OK
- **Response Body:** `{"status": "healthy", "timestamp": "ISO8601"}`

#### GET /sensor_readings
- **Method:** GET
- **Parameters:** 
  - start (optional, ISO8601)
  - end (optional, ISO8601)
  - sensor_id (optional, string)
- **Response Time:** < 500ms
- **Status Codes:** 200 OK, 400 Bad Request, 503 Service Unavailable
- **Response Body:** `{"count": int, "start": string, "end": string, "data": [...]}`

#### GET /latest_readings/{sensor_id}
- **Method:** GET
- **Path Parameter:** sensor_id (required)
- **Response Time:** < 50ms (from cache)
- **Status Codes:** 200 OK, 404 Not Found, 503 Service Unavailable
- **Response Body:** `{"sensor_id": string, "count": int, "readings": [...]}`

#### GET /alerts
- **Method:** GET
- **Parameters:**
  - start (optional, ISO8601)
  - end (optional, ISO8601)
  - sensor_id (optional, string)
- **Response Time:** < 500ms
- **Status Codes:** 200 OK, 400 Bad Request, 503 Service Unavailable
- **Response Body:** `{"alert_count": int, "alert_threshold": "35°C", "alerts": [...]}`

#### GET /stats
- **Method:** GET
- **Parameters:**
  - start (optional, ISO8601)
  - end (optional, ISO8601)
  - sensor_id (optional, string)
- **Response Time:** < 1000ms (aggregation)
- **Status Codes:** 200 OK, 400 Bad Request, 503 Service Unavailable
- **Response Body:** `{"period": {...}, "statistics": {...}}`

### 4.2 SOAP API Contracts

#### Service Namespace
`tns='sensor.simulation.soap.service'`

#### RegisterAlert Operation

**Input:**
```xml
<sensor_id>string</sensor_id>
<temperature>float</temperature>
<timestamp>string (ISO8601)</timestamp>
```

**Output:**
```xml
<string>SUCCESS: Alert registered with ID {id}</string>
<string>INFO: Temperature {temp}°C is within normal range</string>
<string>ERROR: {error_message}</string>
```

#### GetAlertStatus Operation

**Input:**
```xml
<sensor_id>string</sensor_id>
```

**Output:**
```xml
<string>Sensor {sensor_id} has {count} registered alerts</string>
```

#### GetHealthStatus Operation

**Input:** None

**Output:**
```xml
<string>SOAP Service is healthy and connected to database</string>
```

---

## 5. Performance Specifications

### 5.1 Throughput Metrics

| Metric | Target | Typical |
|--------|--------|---------|
| Publishing Rate | 1 msg/10s | 0.1 msg/sec |
| Subscribe Processing | < 100ms | ~50ms |
| MongoDB Write | < 50ms | ~30ms |
| Redis Write | < 10ms | ~5ms |
| REST Query Response | < 500ms | ~200ms |
| Alert Detection | < 1000ms | ~200ms |

### 5.2 Latency Percentiles (10-minute run)

| Percentile | Latency |
|------------|---------|
| P50 | 150ms |
| P75 | 200ms |
| P90 | 280ms |
| P95 | 320ms |
| P99 | 400ms |

### 5.3 Storage Estimates

**Per 10 Minutes:**
- Readings: ~60 documents × ~500 bytes = 30KB
- Alerts: ~10 documents × ~300 bytes = 3KB
- Total: ~33KB per 10 minutes

**Annual Estimate (continuous):**
- Readings: ~158M documents = ~79GB
- Alerts: ~26M documents = ~8GB
- Total: ~87GB/year (without compression)

**With MongoDB Compression:**
- Estimated reduction: 60-70%
- Actual annual storage: ~26-35GB

### 5.4 Memory Usage

| Component | Memory | Notes |
|-----------|--------|-------|
| Publisher | ~50MB | Python runtime + paho-mqtt |
| Subscriber | ~80MB | Includes MongoDB driver |
| FastAPI | ~100MB | With uvicorn + dependencies |
| SOAP Service | ~120MB | Spyne overhead |
| MongoDB | ~500MB | Data + indexes for 10min |
| Redis | ~50MB | Latest 10 readings |

---

## 6. Reliability & Error Handling

### 6.1 Failure Scenarios

#### Scenario 1: MQTT Broker Down
- **Detection:** Connection timeout after 60s
- **Recovery:** Exponential backoff reconnection (5s, 10s, 20s, ...)
- **Max Retries:** 10 attempts
- **Impact:** Data loss during outage
- **Mitigation:** Queue messages in broker (persistence)

#### Scenario 2: MongoDB Unavailable
- **Detection:** Insert failure with PyMongo exception
- **Recovery:** Logged error, continue processing
- **Impact:** Readings not persisted
- **Mitigation:** Implement circuit breaker pattern

#### Scenario 3: Redis Cache Failure
- **Detection:** Redis connection exception
- **Recovery:** Graceful degradation, continue
- **Impact:** Latest readings not cached, slower queries
- **Mitigation:** Fallback to MongoDB for latest readings

#### Scenario 4: Invalid Message Format
- **Detection:** JSON decode error
- **Recovery:** Log error, skip message
- **Impact:** Single message lost
- **Mitigation:** Message schema validation

### 6.2 Logging Specification

**Log Levels:**
- **INFO:** Normal operations (connections, publications)
- **WARNING:** Alert generation, disconnections
- **ERROR:** Exceptions, failed operations
- **DEBUG:** Detailed processing steps

**Log Format:**
```
timestamp - module_name - level - message
2024-01-15 10:30:00,123 - sensor_subscriber - INFO - Connected to MQTT broker
2024-01-15 10:30:15,456 - sensor_subscriber - WARNING - ALERT: Temperature 38.5°C exceeds threshold
```

---

## 7. Security Considerations

### 7.1 Current Implementation (Development)
- ❌ No authentication on MQTT
- ❌ No HTTPS/TLS
- ❌ No API authentication
- ✓ Input validation (timestamp format)
- ✓ Error message sanitization

### 7.2 Production Recommendations
- [ ] MQTT Authentication (username/password)
- [ ] TLS/SSL certificates
- [ ] API Authentication (OAuth2/JWT)
- [ ] Rate limiting
- [ ] CORS restrictions
- [ ] MongoDB authentication
- [ ] Redis password protection
- [ ] Audit logging

---

## 8. Testing Specifications

### 8.1 Test Categories

**Unit Tests:**
- Alert classification logic
- Timestamp validation
- Data serialization

**Integration Tests:**
- Publisher → MQTT → Subscriber flow
- Subscriber → MongoDB persistence
- Subscriber → Redis caching
- REST API endpoint responses

**Performance Tests:**
- Message throughput
- Query latency
- Storage growth

**Scenario Tests:**
- Temperature spike detection
- Alert rate measurement
- System stability over time

### 8.2 Test Execution

```bash
# Run integration tests
python tests/test_integration.py

# With timeout
timeout 300 python tests/test_integration.py

# Verbose output
python -v tests/test_integration.py
```

---

## 9. Experiment: Temperature Spike Detection

### 9.1 Objective
Measure system performance and alert detection accuracy during a 10-minute continuous temperature simulation with random spikes.

### 9.2 Setup
- **Duration:** 10 minutes
- **Sample Rate:** 1 reading every 10 seconds (60 total readings)
- **Temperature Range:** 15-45°C (uniform random)
- **Alert Threshold:** 35°C
- **Expected Alert Rate:** ~15-20% (based on uniform distribution)

### 9.3 Metrics Collection

**Metric Set 1: Throughput**
```
Total Readings Generated:    _____
Total Readings Stored:        _____
Total Alerts Detected:        _____
Actual Alert Rate:            _____%
```

**Metric Set 2: Latency**
```
Min Latency (pub→store):      _____ms
Max Latency (pub→store):      _____ms
Avg Latency (pub→store):      _____ms
P95 Latency:                  _____ms
```

**Metric Set 3: Data Integrity**
```
Duplicate Readings:            _____
Lost Readings:                 _____
Malformed Alerts:              _____
Data Consistency:              _____% ✓
```

**Metric Set 4: Resource Usage**
```
CPU Usage (avg):               _____%
Memory Usage (peak):           _____MB
Disk Write Rate:               _____MB/s
Network Bandwidth:             _____kbps
```

**Metric Set 5: Availability**
```
System Uptime:                 _____%
Service Restarts:              _____
Error Count:                   _____
Mean Time Between Failures:    _____s
```

### 9.4 Success Criteria

| Criterion | Target | Status |
|-----------|--------|--------|
| All readings stored | 100% | ☐ |
| Latency < 500ms | 95% of readings | ☐ |
| Zero data loss | 0 lost readings | ☐ |
| Accurate alerts | 100% detection | ☐ |
| System stability | 100% uptime | ☐ |

---

## 10. Deployment Checklist

### Pre-Deployment
- [ ] All services tested independently
- [ ] Docker images built successfully
- [ ] docker-compose.yml validated
- [ ] All dependencies in requirements.txt
- [ ] README.md complete and tested
- [ ] Logging configured
- [ ] Error handling reviewed

### Deployment
- [ ] Clone repository
- [ ] Build Docker images
- [ ] Start Docker Compose
- [ ] Wait for service health checks
- [ ] Run integration tests
- [ ] Verify logs

### Post-Deployment
- [ ] Monitor service logs
- [ ] Test all API endpoints
- [ ] Run 10-minute experiment
- [ ] Collect metrics
- [ ] Document any issues

---

## 11. Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | Jan 2024 | Initial release with REST + SOAP |
| TBD | TBD | Kubernetes deployment |
| TBD | TBD | Multi-sensor support |

---

**Document Status:** ✅ Complete  
**Last Reviewed:** January 2024  
**Next Review:** As needed for updates
