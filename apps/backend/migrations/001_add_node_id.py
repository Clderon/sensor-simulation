"""
Migración 001: Agregar campo node_id a documentos existentes
Ejecutar: python -m migrations.001_add_node_id
"""

import os
from datetime import datetime
from pymongo import MongoClient
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuración MongoDB
MONGO_URL = os.getenv("MONGO_URL", "mongodb://root:admin@mongo:27017/sensor_db?authSource=admin")
DB_NAME = os.getenv("MONGO_DB", "sensor_db")
COLLECTION_NAME = "sensor_data"


def run_migration():
    """Ejecuta la migración"""
    try:
        client = MongoClient(MONGO_URL)
        db = client[DB_NAME]
        collection = db[COLLECTION_NAME]

        logger.info("📊 Iniciando migración: Agregando node_id a documentos...")

        # Contar documentos sin node_id
        count_without_node_id = collection.count_documents({"node_id": {"$exists": False}})
        logger.info(f"   Documentos sin node_id: {count_without_node_id}")

        if count_without_node_id > 0:
            # Agregar node_id = 1 a todos los documentos existentes (como dato histórico/default)
            result = collection.update_many(
                {"node_id": {"$exists": False}},
                {"$set": {"node_id": 1, "migration_date": datetime.utcnow()}}
            )
            logger.info(f"   ✅ Actualizados {result.modified_count} documentos")

        # Crear índice en node_id para queries rápidas
        logger.info("   Creando índice en node_id...")
        collection.create_index("node_id")
        collection.create_index([("node_id", 1), ("timestamp_ms", -1)])  # Índice compuesto
        logger.info("   ✅ Índices creados")

        # Verificar
        count_with_node_id = collection.count_documents({"node_id": {"$exists": True}})
        logger.info(f"✅ Migración completada: {count_with_node_id} documentos tienen node_id")

        client.close()
        return True

    except Exception as e:
        logger.error(f"❌ Error en migración: {e}")
        return False


if __name__ == "__main__":
    success = run_migration()
    exit(0 if success else 1)
