"""
Endpoints para obtener datos específicos de nodos
Incluye filtrado por node_id y detalles enriquecidos
"""

from fastapi import APIRouter, Query, Path, HTTPException, status
from datetime import datetime, timedelta, timezone
from conn.mongo_connection import get_mongo_collection
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/nodes", tags=["Node Data"])


@router.get(
    "/datos",
    summary="Datos de un nodo específico",
    description="Retorna datos de un nodo específico con filtro por node_id"
)
def get_node_data(
    node_id: int = Query(..., description="ID del nodo (1-6)", ge=1, le=6),
    hours: int = Query(24, description="Últimas N horas"),
    limit: int = Query(None, description="Máximo de registros")
):
    """Obtiene datos de un nodo específico"""
    try:
        collection = get_mongo_collection()

        # Filtrar por tiempo y nodo
        time_threshold = datetime.now(timezone.utc) - timedelta(hours=hours)
        threshold_ms = int(time_threshold.timestamp() * 1000)

        query = collection.find({
            "node_id": node_id,
            "timestamp_ms": {"$gte": threshold_ms}
        }).sort("timestamp_ms", 1)

        if limit:
            docs = list(query.limit(limit))
        else:
            docs = list(query)

        # Preparar datos
        data = []
        for doc in docs:
            doc.pop("_id", None)
            data.append(doc)

        return {
            "node_id": node_id,
            "total": len(data),
            "datos": data
        }

    except Exception as e:
        logger.error(f"Error obteniendo datos del nodo {node_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error obteniendo datos del nodo"
        )


@router.get(
    "/{node_id}/ultimo",
    summary="Última lectura de un nodo",
    description="Retorna el último dato registrado de un nodo"
)
def get_latest_node_data(node_id: int = Path(..., description="ID del nodo (1-6)", ge=1, le=6)):
    """Obtiene el último registro de un nodo"""
    try:
        collection = get_mongo_collection()

        # Buscar el documento más reciente del nodo
        doc = collection.find_one(
            {"node_id": node_id},
            sort=[("timestamp_ms", -1)]
        )

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No data found for node {node_id}"
            )

        doc.pop("_id", None)
        return doc

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error obteniendo último dato del nodo {node_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error obteniendo datos del nodo"
        )


@router.get(
    "/todos/ultimos",
    summary="Últimas lecturas de todos los nodos",
    description="Retorna el último dato de cada uno de los 6 nodos"
)
def get_all_latest_nodes():
    """Obtiene el último registro de cada nodo"""
    try:
        collection = get_mongo_collection()

        data = {}
        for node_id in range(1, 7):
            doc = collection.find_one(
                {"node_id": node_id},
                sort=[("timestamp_ms", -1)]
            )

            if doc:
                doc.pop("_id", None)
                data[f"node_{node_id}"] = doc
            else:
                data[f"node_{node_id}"] = None

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "nodos": data
        }

    except Exception as e:
        logger.error(f"Error obteniendo últimos datos de todos los nodos: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error obteniendo datos"
        )


@router.get(
    "/estadisticas/{node_id}",
    summary="Estadísticas de un nodo",
    description="Retorna estadísticas (promedio, min, max) de un nodo"
)
def get_node_statistics(
    node_id: int = Path(..., description="ID del nodo (1-6)", ge=1, le=6),
    hours: int = Query(24, description="Últimas N horas")
):
    """Calcula estadísticas de un nodo"""
    try:
        collection = get_mongo_collection()

        # Filtrar por tiempo y nodo
        time_threshold = datetime.now(timezone.utc) - timedelta(hours=hours)
        threshold_ms = int(time_threshold.timestamp() * 1000)

        docs = list(collection.find({
            "node_id": node_id,
            "timestamp_ms": {"$gte": threshold_ms}
        }).sort("timestamp_ms", 1))

        if not docs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No data found for node {node_id}"
            )

        # Calcular estadísticas
        co2_values = [d.get("co2", 0) for d in docs if "co2" in d]
        temp_values = [d.get("temperatura", 0) for d in docs if "temperatura" in d]
        humidity_values = [d.get("humedad", 0) for d in docs if "humedad" in d]

        stats = {
            "node_id": node_id,
            "hours": hours,
            "total_readings": len(docs),
            "co2": {
                "promedio": round(sum(co2_values) / len(co2_values), 2) if co2_values else None,
                "minimo": min(co2_values) if co2_values else None,
                "maximo": max(co2_values) if co2_values else None,
            },
            "temperatura": {
                "promedio": round(sum(temp_values) / len(temp_values), 2) if temp_values else None,
                "minimo": min(temp_values) if temp_values else None,
                "maximo": max(temp_values) if temp_values else None,
            },
            "humedad": {
                "promedio": round(sum(humidity_values) / len(humidity_values), 2) if humidity_values else None,
                "minimo": min(humidity_values) if humidity_values else None,
                "maximo": max(humidity_values) if humidity_values else None,
            }
        }

        return stats

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error calculando estadísticas del nodo {node_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error calculando estadísticas"
        )
