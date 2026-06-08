# Quick Reference - Sensor Simulation System

## 📂 Estructura del Proyecto

```
sensor-simulation/
├── DOCUMENTACIÓN (Leer en este orden)
│   ├─ README.md ........................ Guía general del proyecto
│   ├─ SUMMARY.md ....................... Resumen ejecutivo ⭐
│   ├─ TECHNICAL_SPECS.md .............. Especificaciones técnicas
│   ├─ DEPLOYMENT.md .................... Cómo desplegar
│   └─ CONFIG.md ........................ Opciones de configuración
│
├── SERVICIOS
│   ├─ sensor_publisher/ ............... Generador de datos
│   ├─ sensor_subscriber/ .............. Procesador + alertas
│   ├─ fastapi_app/ .................... REST API (5 endpoints)
│   └─ soap_service/ ................... Servicio SOAP (3 operaciones)
│
├── PRUEBAS
│   └─ tests/test_integration.py ....... Suite de pruebas (15+ tests)
│
└── CONFIGURACIÓN
    ├─ docker-compose.yml ............ Orquestación (7 servicios)
    └─ mosquitto/mosquitto.conf ...... Configuración MQTT
```

---

## 🚀 Comandos Esenciales

### Iniciar Sistema
```bash
docker-compose up -d              # Iniciar todos los servicios
docker-compose ps                  # Verificar estado
docker-compose logs -f             # Ver logs en tiempo real
```

### Verificación
```bash
curl http://localhost:8000/health  # REST API health
open http://localhost:8000/docs    # OpenAPI documentation
curl http://localhost:8001/?wsdl   # SOAP WSDL
```

### Acceso a Datos
```bash
curl http://localhost:8000/sensor_readings
curl http://localhost:8000/latest_readings/temperature_sensor_01
curl http://localhost:8000/alerts
curl http://localhost:8000/stats
```

### Pruebas
```bash
pip install -r tests/requirements.txt
python tests/test_integration.py   # Ejecutar suite de pruebas
```

### Detener Sistema
```bash
docker-compose down                # Detener servicios
docker-compose down -v             # Detener + eliminar volúmenes
```

---

## 🔌 Puertos y Servicios

| Servicio | Tipo | Puerto | URL |
|----------|------|--------|-----|
| MQTT Broker | MQTT | 2883 | mqtt://localhost:2883 |
| MongoDB | Database | 27017 | mongodb://localhost:27017 |
| Redis | Cache | 6379 | redis://localhost:6379 |
| REST API | HTTP | 8000 | http://localhost:8000 |
| SOAP Service | SOAP | 8001 | http://localhost:8001 |

---

## 📡 REST API Endpoints

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/sensor_readings` | Consultar lecturas (con filtros) |
| GET | `/latest_readings/{sensor_id}` | Últimas 10 lecturas (cache) |
| GET | `/alerts` | Alertas de temperatura (>35°C) |
| GET | `/stats` | Estadísticas agregadas |

### Ejemplos

```bash
# Health check
curl http://localhost:8000/health | jq

# Lecturas últimas 2 horas
curl "http://localhost:8000/sensor_readings?start=2024-01-15T08:00:00Z&end=2024-01-15T10:00:00Z" | jq

# Últimas 10 lecturas en caché
curl http://localhost:8000/latest_readings/temperature_sensor_01 | jq

# Alertas generadas
curl http://localhost:8000/alerts | jq

# Estadísticas
curl http://localhost:8000/stats | jq '.statistics'
```

---

## 🌐 SOAP Service

### Operaciones Disponibles

1. **RegisterAlert** - Registrar alerta de temperatura
2. **GetAlertStatus** - Obtener cantidad de alertas
3. **GetHealthStatus** - Verificar estado del servicio

### Acceso al WSDL

```bash
curl http://localhost:8001/?wsdl
```

---

## 🗄️ Acceso a Bases de Datos

### MongoDB
```bash
# Conectar
docker exec -it sensor-simulation-mongodb-1 mongosh

# Dentro de MongoDB:
use sensor_data
db.readings.find().limit(5)
db.alerts.countDocuments()
db.readings.countDocuments()
```

### Redis
```bash
# Conectar
docker exec -it sensor-simulation-redis-1 redis-cli

# Dentro de Redis:
KEYS *
LRANGE temperature_sensor_01 0 9
LLEN temperature_sensor_01
```

---

## 📊 Flujo de Datos

```
Publisher (cada 10s)
   ↓ MQTT Publish
Broker Mosquitto
   ↓ MQTT Subscribe
Subscriber
   ├─ Clasifica (temp > 35°C)
   ├─ Persiste MongoDB
   ├─ Cachea Redis
   └─ Log
      ↓
MongoDB (readings/alerts)  ← Redis (latest 10)
      ↓                        ↑
      └────── REST API ─────────┘
            ↓
         Client
```

---

## 🧪 Pruebas de Integración

Ejecutar después de 30 segundos de iniciar el sistema:

```bash
# Instalar dependencias
pip install -r tests/requirements.txt

# Ejecutar tests
python tests/test_integration.py

# Resultado esperado:
# ✓ Health check passed
# ✓ Sensor readings endpoint: XX readings retrieved
# ✓ Service communication verified
# etc.
```

---

## 🐛 Troubleshooting

### Servicios no inician
```bash
docker-compose down -v
docker-compose up -d
```

### No hay datos
```bash
# Esperar 30+ segundos
sleep 30
docker-compose logs sensor-publisher | tail -5
docker-compose logs sensor-subscriber | tail -5
```

### MongoDB no responde
```bash
docker-compose restart mongodb
sleep 10
docker-compose restart sensor-subscriber fastapi-app
```

### Puerto en uso
```bash
# Cambiar puerto en docker-compose.yml
# ports: ["8001:80"]  →  ports: ["8002:80"]
docker-compose up -d
```

---

## 📚 Documentación

| Archivo | Contenido |
|---------|----------|
| **README.md** | Guía general y setup |
| **SUMMARY.md** | Resumen ejecutivo (LEE PRIMERO) |
| **TECHNICAL_SPECS.md** | Especificaciones técnicas y experimento |
| **DEPLOYMENT.md** | Guía de despliegue paso a paso |
| **CONFIG.md** | Opciones de configuración |
| **QUICK_REFERENCE.md** | Este archivo |

---

## 🎯 Inicio Rápido (5 minutos)

1. **Clonar e iniciar:**
   ```bash
   docker-compose up -d
   ```

2. **Esperar inicialización:**
   ```bash
   sleep 30
   ```

3. **Verificar:**
   ```bash
   curl http://localhost:8000/health
   ```

4. **Acceder documentación:**
   ```bash
   # Abrir en navegador
   http://localhost:8000/docs
   ```

5. **Ejecutar pruebas (opcional):**
   ```bash
   python tests/test_integration.py
   ```

---

## 📋 Checklist de Implementación

- ✅ 4 servicios desacoplados
- ✅ REST API (5 endpoints)
- ✅ SOAP Service (3 operaciones)
- ✅ Alert classification (temp > 35°C)
- ✅ MongoDB persistence
- ✅ Redis caching
- ✅ Integration tests
- ✅ Complete documentation

---

## ℹ️ Información del Proyecto

- **Proyecto:** Sensor Simulation System
- **Entregable:** 2 - Núcleo de Integración
- **Versión:** 1.0.0
- **Estado:** ✅ Production Ready
- **Fecha:** Enero 2024

---

## 🤝 Soporte

- Detalles técnicos → `TECHNICAL_SPECS.md`
- Despliegue → `DEPLOYMENT.md`
- Configuración → `CONFIG.md`
- API Docs → http://localhost:8000/docs
- SOAP WSDL → http://localhost:8001/?wsdl

---

**¡Sistema listo para operaciones! 🚀**
