import json
import logging
from datetime import datetime, timedelta

from conn.mongo_connection import get_mongo_collection
from conn.redis_connection import get_redis_client
from fastapi import FastAPI, HTTPException, Query, Depends
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from util.utils import datetime_format, is_valid_datetime
from routes_grafana import router as grafana_router
from routes_auth import router as auth_router
from routes_node_data import router as node_router
from routes_billing import router as billing_router
from routes_culqi import router as culqi_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Sensor Simulation API",
    description="REST API for sensor readings and alert management with JWT Authentication",
    version="2.0.0"
)

# CORS - Permitir requests desde el frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Registrar routers
app.include_router(auth_router)
app.include_router(grafana_router)
app.include_router(node_router)
app.include_router(billing_router)
app.include_router(culqi_router)

collection = get_mongo_collection()
alerts_collection = None
redis_client = get_redis_client()

if collection is not None:
    alerts_collection = collection.database["alerts"]


@app.get("/", tags=["System"])
def root():
    """Root endpoint - returns API info"""
    return {
        "name": "Sensor Simulation API",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health", tags=["System"])
def health_check():
    """Verify API is operational"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }


@app.get("/sensor_readings", tags=["Readings"])
def get_sensor_readings(
    start: str = Query(None, description="Start timestamp (ISO 8601)"),
    end: str = Query(None, description="End timestamp (ISO 8601)"),
    sensor_id: str = Query(None, description="Filter by sensor ID")
):
    """
    Retrieve sensor readings within a time range.
    - Default range: last 1 hour if no dates provided
    - Returns error if timestamps are not in ISO 8601 format
    """
    try:
        if not end:
            end = datetime.utcnow().strftime(datetime_format)
        if not start:
            start = (datetime.utcnow() - timedelta(hours=1)).strftime(datetime_format)

        if not is_valid_datetime(start) or not is_valid_datetime(end):
            raise HTTPException(
                status_code=400,
                detail="Invalid datetime format. Use ISO 8601 format (e.g., 2024-01-15T10:30:00Z)"
            )

        query = {"timestamp": {"$gte": start, "$lte": end}}
        if sensor_id:
            query["sensor_id"] = sensor_id

        if collection is not None:
            data = list(collection.find(query).limit(1000))
            for doc in data:
                doc["_id"] = str(doc["_id"])
            return {
                "count": len(data),
                "start": start,
                "end": end,
                "data": data
            }
        else:
            raise HTTPException(status_code=503, detail="Database connection failed")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving sensor readings: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/latest_readings/{sensor_id}", tags=["Readings"])
def get_latest_readings(sensor_id: str):
    """Retrieve the 10 most recent readings for a specific sensor from cache"""
    try:
        if not redis_client:
            raise HTTPException(status_code=503, detail="Cache unavailable")

        data = redis_client.lrange(sensor_id, 0, 9)
        if not data:
            raise HTTPException(status_code=404, detail=f"No readings found for sensor {sensor_id}")

        return {
            "sensor_id": sensor_id,
            "count": len(data),
            "readings": [json.loads(entry) for entry in data]
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving latest readings: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/alerts", tags=["Alerts"])
def get_alerts(
    start: str = Query(None, description="Start timestamp (ISO 8601)"),
    end: str = Query(None, description="End timestamp (ISO 8601)"),
    sensor_id: str = Query(None, description="Filter by sensor ID")
):
    """
    Retrieve temperature alerts (readings exceeding 35°C threshold).
    - Default range: last 1 hour if no dates provided
    - Returns alert records with sensor ID, temperature, and timestamp
    """
    try:
        if not alerts_collection:
            raise HTTPException(status_code=503, detail="Alerts collection unavailable")

        if not end:
            end = datetime.utcnow().strftime(datetime_format)
        if not start:
            start = (datetime.utcnow() - timedelta(hours=1)).strftime(datetime_format)

        if not is_valid_datetime(start) or not is_valid_datetime(end):
            raise HTTPException(
                status_code=400,
                detail="Invalid datetime format. Use ISO 8601 format"
            )

        query = {"timestamp": {"$gte": start, "$lte": end}}
        if sensor_id:
            query["sensor_id"] = sensor_id

        alerts = list(alerts_collection.find(query).limit(1000))
        for alert in alerts:
            alert["_id"] = str(alert["_id"])
            alert["reading_id"] = str(alert["reading_id"])

        return {
            "alert_count": len(alerts),
            "alert_threshold": "35°C",
            "start": start,
            "end": end,
            "alerts": alerts
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving alerts: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/stats", tags=["Analytics"])
def get_statistics(
    start: str = Query(None, description="Start timestamp (ISO 8601)"),
    end: str = Query(None, description="End timestamp (ISO 8601)"),
    sensor_id: str = Query(None, description="Filter by sensor ID")
):
    """
    Retrieve temperature statistics for the specified time range.
    - Metrics: average, minimum, maximum, count, alert count
    - Default range: last 1 hour if no dates provided
    """
    try:
        if collection is None or alerts_collection is None:
            raise HTTPException(status_code=503, detail="Database unavailable")

        if not end:
            end = datetime.utcnow().strftime(datetime_format)
        if not start:
            start = (datetime.utcnow() - timedelta(hours=1)).strftime(datetime_format)

        if not is_valid_datetime(start) or not is_valid_datetime(end):
            raise HTTPException(
                status_code=400,
                detail="Invalid datetime format. Use ISO 8601 format"
            )

        match_stage = {"timestamp": {"$gte": start, "$lte": end}}
        if sensor_id:
            match_stage["dispositivo_id"] = sensor_id

        pipeline = [
            {"$match": match_stage},
            {
                "$group": {
                    "_id": None,
                    "avg_temp": {"$avg": "$dht22.temperatura_c"},
                    "min_temp": {"$min": "$dht22.temperatura_c"},
                    "max_temp": {"$max": "$dht22.temperatura_c"},
                    "reading_count": {"$sum": 1}
                }
            }
        ]

        stats = list(collection.aggregate(pipeline))

        alert_count_pipeline = [
            {"$match": {"timestamp": {"$gte": start, "$lte": end}}},
        ]
        if sensor_id:
            alert_count_pipeline[0]["$match"]["dispositivo_id"] = sensor_id

        alert_count_pipeline.append({"$count": "total"})
        alert_result = list(alerts_collection.aggregate(alert_count_pipeline))
        alert_count = alert_result[0]["total"] if alert_result else 0

        if stats:
            stats[0]["alert_count"] = alert_count
            stats[0].pop("_id")
            stats[0]["avg_temp"] = round(stats[0].get("avg_temp", 0), 2)
            stats[0]["min_temp"] = round(stats[0].get("min_temp", 0), 2)
            stats[0]["max_temp"] = round(stats[0].get("max_temp", 0), 2)

            return {
                "period": {
                    "start": start,
                    "end": end
                },
                "statistics": stats[0]
            }
        else:
            return {
                "period": {
                    "start": start,
                    "end": end
                },
                "statistics": {
                    "reading_count": 0,
                    "alert_count": 0,
                    "message": "No data available for the specified period"
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error calculating statistics: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
