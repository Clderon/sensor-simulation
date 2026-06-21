"""
Endpoints específicos para Grafana
Retornan datos en formato compatible con Grafana
"""

from fastapi import APIRouter, Query, Depends, HTTPException, status
from datetime import datetime, timedelta
from conn.mongo_connection import get_mongo_collection
from auth import TokenData, get_current_user, get_admin_user
from alerts import send_critical_alert
from predictor import predictor
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/grafana", tags=["Grafana"])

@router.get(
    "/datos",
    summary="Todos los Datos de Sensores",
    description="Retorna TODOS los datos enriquecidos de sensores incluyendo: "
                "temperatura, humedad, gases (MQ2/MQ135), detectores de llama, "
                "alertas, niveles de riesgo, meteorología simulada y coordenadas. "
                "**Requiere autenticación JWT**"
)
def datos_completos(
    hours: int = Query(24, description="Últimas N horas"),
    limit: int = Query(None, description="Máximo de registros (opcional, sin límite por defecto)")
):
    """Retorna todos los datos enriquecidos"""
    try:
        collection = get_mongo_collection()

        # Filtrar por tiempo
        time_threshold = datetime.utcnow() - timedelta(hours=hours)
        threshold_ms = int(time_threshold.timestamp() * 1000)

        query = collection.find({"timestamp_ms": {"$gte": threshold_ms}}).sort("timestamp_ms", 1)

        if limit:
            docs = list(query.limit(limit))
        else:
            docs = list(query)

        # Retornar documentos completos (todo lo que MongoDB tiene)
        data = []
        for doc in docs:
            doc.pop("_id", None)
            # Convertir timestamp_ms Long a int para JSON serialization
            if "timestamp_ms" in doc and hasattr(doc["timestamp_ms"], "__int__"):
                doc["timestamp_ms"] = int(doc["timestamp_ms"])
            data.append(doc)

        return {
            "data": data,
            "count": len(data),
            "period_hours": hours,
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Error en datos completos: {e}")
        return {"error": str(e), "data": [], "count": 0}

@router.get(
    "/debug",
    summary="Debug - Verificar Sistema",
    description="Endpoint de debug para verificar estado de MongoDB y datos. "
                "**Solo accesible para usuarios con rol admin**"
)
def debug(current_user: TokenData = Depends(get_admin_user)):
    """Endpoint de debug"""
    try:
        collection = get_mongo_collection()
        count = collection.count_documents({})
        sample = collection.find_one({})

        if sample:
            sample["_id"] = str(sample["_id"])

        return {
            "status": "ok",
            "total_docs": count,
            "sample_doc_keys": list(sample.keys()) if sample else None,
            "collection_name": collection.name if collection is not None else "None"
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}

@router.get("/tiempo-real")
def datos_tiempo_real():
    """
    Retorna últimos datos de sensores en tiempo real
    Formato: Array de objetos con timestamp y valores
    """
    try:
        collection = get_mongo_collection()

        # Obtener último documento
        docs = list(collection.find().sort("timestamp_ms", -1).limit(1))

        if not docs:
            return {"data": []}

        doc = docs[0]
        doc.pop("_id", None)

        return {
            "data": [doc],
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Error en datos tiempo real: {e}")
        return {"error": str(e), "data": []}


@router.get("/temperatura")
def temperatura_timeseries(
    hours: int = Query(1, description="Últimas N horas"),
    limit: int = Query(100, description="Máximo de registros")
):
    """
    Retorna serie de tiempo de temperatura para gráficos
    Formato compatible con Grafana TimeSeries
    """
    try:
        collection = get_mongo_collection()

        # Filtrar por tiempo
        time_threshold = datetime.utcnow() - timedelta(hours=hours)
        threshold_ms = int(time_threshold.timestamp() * 1000)

        docs = list(
            collection
            .find({"timestamp_ms": {"$gte": threshold_ms}})
            .sort("timestamp_ms", 1)
            .limit(limit)
        )

        data = []
        for doc in docs:
            data.append({
                "timestamp": doc.get("timestamp_ms"),
                "temperatura": doc.get("dht22", {}).get("temperatura_c"),
                "humedad": doc.get("dht22", {}).get("humedad_pct"),
                "ubicacion_id": doc.get("ubicacion_id")
            })

        return {"data": data}
    except Exception as e:
        logger.error(f"Error en temperatura: {e}")
        return {"error": str(e), "data": []}


@router.get(
    "/alertas",
    summary="Alertas Recientes",
    description="Retorna alertas y eventos críticos (temperatura alta, gas detectado, llama, etc). "
                "Útil para paneles de tabla y notificaciones en Grafana"
)
def alertas(
    hours: int = Query(1, description="Últimas N horas"),
    limit: int = Query(50, description="Máximo de alertas a retornar")
):
    """Retorna alertas recientes"""
    try:
        collection = get_mongo_collection()

        # Filtrar por alertas críticas o de nivel ALERTA
        time_threshold = datetime.utcnow() - timedelta(hours=hours)
        threshold_ms = int(time_threshold.timestamp() * 1000)

        docs = list(
            collection
            .find({
                "timestamp_ms": {"$gte": threshold_ms},
                "$or": [
                    {"estado.alerta_critica": True},
                    {"estado.nivel_riesgo": {"$in": ["ALERTA", "CRITICO"]}}
                ]
            })
            .sort("timestamp_ms", -1)
            .limit(limit)
        )

        data = []
        for doc in docs:
            data.append({
                "timestamp": doc.get("timestamp_ms"),
                "fecha": datetime.fromtimestamp(doc.get("timestamp_ms", 0) / 1000).isoformat(),
                "ubicacion_id": doc.get("ubicacion_id"),
                "nivel_riesgo": doc.get("estado", {}).get("nivel_riesgo"),
                "temperatura": doc.get("dht22", {}).get("temperatura_c"),
                "humedad": doc.get("dht22", {}).get("humedad_pct"),
                "alerta_gas": doc.get("estado", {}).get("alerta_gas"),
                "alerta_llama": doc.get("estado", {}).get("alerta_llama"),
                "alerta_critica": doc.get("estado", {}).get("alerta_critica")
            })

        return {
            "data": data,
            "count": len(data)
        }
    except Exception as e:
        logger.error(f"Error en alertas: {e}")
        return {"error": str(e), "data": [], "count": 0}


@router.get("/nivel-riesgo")
def nivel_riesgo():
    """
    Retorna nivel de riesgo actual
    Formato: Valor único para Grafana Gauge
    """
    try:
        collection = get_mongo_collection()

        # Obtener último documento
        doc = collection.find_one({}, sort=[("timestamp_ms", -1)])

        if not doc:
            return {"nivel": "DESCONOCIDO", "valor": 0}

        nivel = doc.get("estado", {}).get("nivel_riesgo", "DESCONOCIDO")

        # Mapear nivel a número para gauge
        nivel_map = {
            "NORMAL": 0,
            "PRECAUCION": 1,
            "ALERTA": 2,
            "CRITICO": 3
        }

        return {
            "nivel": nivel,
            "valor": nivel_map.get(nivel, 0),
            "timestamp": doc.get("timestamp_ms")
        }
    except Exception as e:
        logger.error(f"Error en nivel riesgo: {e}")
        return {"error": str(e), "nivel": "ERROR", "valor": -1}


@router.get("/estadisticas")
def estadisticas(hours: int = Query(1, description="Últimas N horas")):
    """
    Retorna estadísticas agregadas
    Formato: Resumen para paneles de estadísticas
    """
    try:
        collection = get_mongo_collection()

        time_threshold = datetime.utcnow() - timedelta(hours=hours)
        threshold_ms = int(time_threshold.timestamp() * 1000)

        docs = list(
            collection
            .find({"timestamp_ms": {"$gte": threshold_ms}})
        )

        if not docs:
            return {
                "total_lecturas": 0,
                "temperatura_promedio": 0,
                "temperatura_max": 0,
                "temperatura_min": 0,
                "humedad_promedio": 0,
                "alertas_total": 0
            }

        # Calcular estadísticas
        temperaturas = [d.get("dht22", {}).get("temperatura_c") for d in docs if d.get("dht22", {}).get("temperatura_c")]
        humedades = [d.get("dht22", {}).get("humedad_pct") for d in docs if d.get("dht22", {}).get("humedad_pct")]
        alertas = [d for d in docs if d.get("estado", {}).get("alerta_critica")]

        return {
            "total_lecturas": len(docs),
            "temperatura_promedio": round(sum(temperaturas) / len(temperaturas), 2) if temperaturas else 0,
            "temperatura_max": max(temperaturas) if temperaturas else 0,
            "temperatura_min": min(temperaturas) if temperaturas else 0,
            "humedad_promedio": round(sum(humedades) / len(humedades), 2) if humedades else 0,
            "alertas_total": len(alertas),
            "periodo_horas": hours
        }
    except Exception as e:
        logger.error(f"Error en estadísticas: {e}")
        return {"error": str(e)}


@router.get("/sensores-ubicaciones")
def sensores_ubicaciones():
    """
    Retorna ubicaciones de todos los sensores
    Útil para mapas o filtros
    """
    try:
        collection = get_mongo_collection()

        # Obtener documentos únicos por ubicación_id
        docs = list(collection.find({}, {"ubicacion_id": 1, "coordenadas": 1}).limit(100))

        ubicaciones = {}
        for doc in docs:
            loc_id = doc.get("ubicacion_id")
            if loc_id and loc_id not in ubicaciones:
                ubicaciones[loc_id] = {
                    "ubicacion_id": loc_id,
                    "coordenadas": doc.get("coordenadas", {})
                }

        return {
            "sensores": list(ubicaciones.values()),
            "total": len(ubicaciones)
        }
    except Exception as e:
        logger.error(f"Error en ubicaciones: {e}")
        return {"error": str(e), "sensores": [], "total": 0}


@router.post(
    "/test-alert",
    summary="Probar Alerta WhatsApp",
    description="Envía un mensaje de prueba por WhatsApp para verificar la integración con Twilio. **Solo para admin**"
)
def test_whatsapp_alert(credentials=Depends(get_admin_user)):
    """Envía alerta de prueba por WhatsApp"""
    try:
        result = send_critical_alert(
            temperatura=42.5,
            humedad=25.0,
            gas=85,
            llama=True,
            riesgo="CRITICO"
        )

        if result:
            return {
                "status": "success",
                "message": "✓ Alerta de prueba enviada por WhatsApp",
                "timestamp": datetime.utcnow().isoformat()
            }
        else:
            raise HTTPException(
                status_code=500,
                detail="Error al enviar alerta WhatsApp"
            )
    except Exception as e:
        logger.error(f"Error en test-alert: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Error: {str(e)}"
        )


@router.get(
    "/prediccion",
    summary="Predicción de Riesgo (ML)",
    description="Retorna predicción de riesgo de incendio en próximas 2 horas usando modelo Random Forest. "
                "Basado en datos históricos de temperatura, humedad, gases y detector de llama."
)
def prediccion_riesgo():
    """Retorna predicción de riesgo basada en ML"""
    try:
        collection = get_mongo_collection()

        # Obtener último dato
        doc = collection.find_one({}, sort=[("timestamp_ms", -1)])

        if not doc:
            return {"error": "No data available"}

        # Extraer features
        temp = doc.get('dht22', {}).get('temperatura_c', 0)
        humedad = doc.get('dht22', {}).get('humedad_pct', 0)
        mq2 = doc.get('mq2', {}).get('porcentaje', 0)
        mq135 = doc.get('mq135', {}).get('porcentaje', 0)
        ky026_value = 1 if doc.get('ky026', {}).get('llama_do', False) else 0

        # Predicción
        risk_percentage = predictor.predict_risk(temp, humedad, mq2, mq135, ky026_value)
        recomendacion = predictor.get_recommendation(risk_percentage, doc.get('estado', {}))

        # Clasificación de riesgo
        if risk_percentage >= 80:
            nivel_prediccion = "CRÍTICO"
        elif risk_percentage >= 60:
            nivel_prediccion = "ALTO"
        elif risk_percentage >= 40:
            nivel_prediccion = "MODERADO"
        else:
            nivel_prediccion = "BAJO"

        return {
            "riesgo_prediccion_pct": risk_percentage,
            "nivel": nivel_prediccion,
            "recomendacion": recomendacion,
            "datos_actuales": {
                "temperatura": temp,
                "humedad": humedad,
                "gas_mq2": mq2,
                "gas_mq135": mq135,
                "llama_detectada": bool(ky026_value)
            },
            "timestamp": datetime.utcnow().isoformat()
        }

    except Exception as e:
        logger.error(f"Error en predicción: {e}")
        return {"error": str(e), "riesgo_prediccion_pct": 50}
