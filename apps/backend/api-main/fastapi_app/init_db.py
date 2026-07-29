"""
Script de inicialización de base de datos
Crea colecciones e índices necesarios
"""

from conn.mongo_connection import get_mongo_connection
import logging

logger = logging.getLogger(__name__)


def init_database():
    """Inicializa las colecciones y índices de la BD"""
    try:
        db = get_mongo_connection()
        if not db:
            logger.error("Failed to connect to database")
            return False

        # Crear colección de suscripciones si no existe
        if "subscriptions" not in db.list_collection_names():
            db.create_collection("subscriptions")
            logger.info("✓ Created subscriptions collection")
        else:
            logger.info("✓ Subscriptions collection already exists")

        # Crear índices
        subscriptions_col = db.subscriptions

        # Índice en user_id
        subscriptions_col.create_index("user_id", unique=False)
        logger.info("✓ Created index on user_id")

        # Índice en status
        subscriptions_col.create_index("status", unique=False)
        logger.info("✓ Created index on status")

        # Índice en mp_payment_id
        subscriptions_col.create_index("mp_payment_id", unique=False)
        logger.info("✓ Created index on mp_payment_id")

        # Índice compuesto
        subscriptions_col.create_index(
            [("user_id", 1), ("status", 1)],
            name="user_status_index"
        )
        logger.info("✓ Created composite index on (user_id, status)")

        logger.info("✅ Database initialization completed successfully")
        return True

    except Exception as e:
        logger.error(f"Error initializing database: {e}")
        return False


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_database()
