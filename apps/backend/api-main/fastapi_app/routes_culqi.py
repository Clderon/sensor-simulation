"""
Endpoints para integración con Culqi
Maneja suscripciones, pagos y webhooks
"""

from fastapi import APIRouter, Query, Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse
from datetime import datetime, timedelta, timezone
from typing import Optional
import os
import logging
import json
import requests

from conn.mongo_connection import get_mongo_collection
from pymongo import MongoClient

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/culqi", tags=["Culqi"])

# Culqi API
CULQI_PUBLIC_KEY = os.getenv("CULQI_PUBLIC_KEY")
CULQI_SECRET_KEY = os.getenv("CULQI_SECRET_KEY")
CULQI_API_BASE = "https://api.culqi.com/v2"

def get_mongo_db():
    """Obtiene la conexión a MongoDB"""
    try:
        mongo_client = MongoClient("mongodb://sensor-simulation-mongodb-1/sensor_db")
        return mongo_client["sensor_db"]
    except Exception as e:
        logger.error(f"MongoDB connection error: {e}")
        return None

# Planes disponibles (Precios en Soles PEN para testing)
PLANS = {
    "starter": {
        "title": "Starter",
        "price": 1.00,
        "currency": "PEN",
        "interval": "month"
    },
    "professional": {
        "title": "Professional",
        "price": 2.00,
        "currency": "PEN",
        "interval": "month"
    },
    "enterprise": {
        "title": "Enterprise",
        "price": 3.00,
        "currency": "PEN",
        "interval": "month"
    }
}


@router.post(
    "/create-token",
    summary="Crear token de tarjeta",
    description="Crea un token de tarjeta en Culqi (para testing)"
)
def create_card_token(
    card_number: str = Query(..., description="Número de tarjeta"),
    cvv: str = Query(..., description="CVV"),
    expiration_month: int = Query(..., description="Mes de expiración"),
    expiration_year: int = Query(..., description="Año de expiración"),
    email: str = Query(..., description="Email del cliente"),
    user_id: str = Query(..., description="User ID para metadata")
):
    """Crea un token de tarjeta en Culqi"""
    try:
        headers = {
            "Authorization": f"Bearer {CULQI_PUBLIC_KEY}",
            "Content-Type": "application/json"
        }

        payload = {
            "card_number": card_number,
            "cvv": cvv,
            "expiration_month": str(expiration_month),
            "expiration_year": str(expiration_year),
            "email": email,
            "metadata": {
                "user_id": user_id
            }
        }

        logger.info(f"Creating token for user {user_id}")

        response = requests.post(
            f"{CULQI_API_BASE}/tokens",
            json=payload,
            headers=headers,
            timeout=10
        )

        logger.info(f"Culqi Token Response: {response.status_code}")

        if response.status_code in [200, 201]:
            data = response.json()
            return {
                "status": "success",
                "token_id": data.get("id"),
                "last_four": data.get("last_four"),
                "card_brand": data.get("iin", {}).get("card_brand")
            }
        else:
            error_data = response.json()
            logger.error(f"Error creating token: {error_data}")
            raise HTTPException(
                status_code=response.status_code,
                detail=error_data.get("merchant_message", "Error al crear token")
            )

    except requests.RequestException as e:
        logger.error(f"Request error: {e}")
        raise HTTPException(status_code=500, detail=f"Error de conexión: {str(e)}")
    except Exception as e:
        logger.error(f"Error in create_card_token: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/create-charge",
    summary="Crear cargo/pago",
    description="Crea un cargo en Culqi usando un token"
)
def create_charge(
    token_id: str = Query(..., description="Token ID de la tarjeta"),
    user_id: str = Query(..., description="User ID"),
    plan: str = Query(..., description="Plan: starter, professional, enterprise"),
    billing_cycle: str = Query("monthly", description="monthly o yearly"),
    email: str = Query(..., description="Email del cliente")
):
    """Crea un cargo en Culqi"""
    try:
        if plan not in PLANS:
            raise HTTPException(status_code=400, detail=f"Plan '{plan}' no válido")

        plan_data = PLANS[plan]

        # Calcular precio en céntimos (Culqi trabaja en céntimos)
        if billing_cycle == "yearly":
            price_cents = int((plan_data["price"] * 12 * 0.9) * 100)  # 10% descuento
        else:
            price_cents = int(plan_data["price"] * 100)

        headers = {
            "Authorization": f"Bearer {CULQI_SECRET_KEY}",
            "Content-Type": "application/json"
        }

        payload = {
            "amount": price_cents,
            "currency_code": "PEN",
            "email": email,
            "source_id": token_id,
            "description": f"{plan_data['title']} - Suscripción {billing_cycle}",
            "capture": True,
            "metadata": {
                "user_id": user_id,
                "plan": plan,
                "billing_cycle": billing_cycle
            }
        }

        logger.info(f"Creating charge for user {user_id}, amount: {price_cents} céntimos")

        response = requests.post(
            f"{CULQI_API_BASE}/charges",
            json=payload,
            headers=headers,
            timeout=10
        )

        logger.info(f"Culqi Charge Response: {response.status_code}")

        if response.status_code in [200, 201]:
            charge_data = response.json()
            charge_id = charge_data.get("id")

            # Guardar suscripción en BD si el cargo fue exitoso
            outcome = charge_data.get("outcome", {})
            # Culqi retorna "venta_exitosa" o "succesfull_request"
            if outcome.get("type") in ["succesfull_request", "venta_exitosa"]:
                db = get_mongo_db()
                if db is not None:
                    subscription_doc = {
                        "user_id": user_id,
                        "plan": plan,
                        "billing_cycle": billing_cycle,
                        "status": "active",
                        "culqi_charge_id": charge_id,
                        "amount": plan_data["price"],
                        "currency": "PEN",
                        "created_at": datetime.now(timezone.utc),
                        "updated_at": datetime.now(timezone.utc),
                        "start_date": datetime.now(timezone.utc),
                        "end_date": datetime.now(timezone.utc) + timedelta(days=365 if billing_cycle == "yearly" else 30),
                        "payer_email": email
                    }

                    db.subscriptions.update_one(
                        {"user_id": user_id},
                        {"$set": subscription_doc},
                        upsert=True
                    )
                    logger.info(f"✓ Subscription created for user {user_id}: {plan}")

            return {
                "status": "success",
                "charge_id": charge_id,
                "amount": price_cents,
                "currency": "PEN",
                "plan": plan,
                "user_id": user_id,
                "message": outcome.get("merchant_message")
            }
        else:
            error_data = response.json()
            logger.error(f"Error creating charge: {error_data}")
            raise HTTPException(
                status_code=response.status_code,
                detail=error_data.get("merchant_message", "Error al crear cargo")
            )

    except requests.RequestException as e:
        logger.error(f"Request error: {e}")
        raise HTTPException(status_code=500, detail=f"Error de conexión: {str(e)}")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in create_charge: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/status",
    summary="Estado de suscripción",
    description="Obtiene el estado actual de suscripción del usuario"
)
def get_subscription_status(user_id: str = Query(...)):
    """Obtiene el estado de suscripción del usuario"""
    try:
        db = get_mongo_db()
        if db is None:
            raise HTTPException(status_code=503, detail="Database unavailable")

        subscription = db.subscriptions.find_one(
            {"user_id": user_id},
            sort=[("created_at", -1)]
        )

        if not subscription:
            return {
                "status": "no_subscription",
                "user_id": user_id,
                "message": "El usuario no tiene suscripción activa"
            }

        subscription["_id"] = str(subscription["_id"])
        return {
            "status": "success",
            "subscription": subscription
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in get_subscription_status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/cancel-subscription",
    summary="Cancelar suscripción",
    description="Cancela la suscripción activa del usuario"
)
def cancel_subscription(user_id: str = Query(...)):
    """Cancela suscripción del usuario"""
    try:
        db = get_mongo_db()
        if db is None:
            raise HTTPException(status_code=503, detail="Database unavailable")

        result = db.subscriptions.update_one(
            {"user_id": user_id, "status": "active"},
            {
                "$set": {
                    "status": "cancelled",
                    "cancelled_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc)
                }
            }
        )

        if result.modified_count == 0:
            raise HTTPException(
                status_code=404,
                detail="No active subscription found"
            )

        return {
            "status": "success",
            "message": "Suscripción cancelada",
            "user_id": user_id
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in cancel_subscription: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/webhook",
    summary="Webhook de Culqi",
    description="Recibe notificaciones de pagos desde Culqi"
)
async def handle_webhook(request: Request):
    """
    Webhook para recibir eventos de Culqi
    Tipos de evento: charge.creation.succeeded, charge.creation.failed, subscription.charge.succeeded, etc.
    """
    try:
        body = await request.body()
        data = json.loads(body)

        logger.info(f"Webhook received from Culqi: {data}")

        db = get_mongo_db()
        if db is None:
            return JSONResponse(status_code=503, content={"error": "Database unavailable"})

        # Procesar eventos de Culqi
        event_type = data.get("type")
        resource = data.get("resource", {})

        if event_type == "charge.creation.succeeded":
            charge_id = resource.get("id")
            metadata = resource.get("metadata", {})
            user_id = metadata.get("user_id")
            plan = metadata.get("plan")
            billing_cycle = metadata.get("billing_cycle", "monthly")

            if user_id and plan:
                plan_data = PLANS.get(plan, {})
                subscription_price = plan_data.get("price", 0)
                if billing_cycle == "yearly":
                    subscription_price = subscription_price * 12 * 0.9

                subscription_doc = {
                    "user_id": user_id,
                    "plan": plan,
                    "billing_cycle": billing_cycle,
                    "status": "active",
                    "culqi_charge_id": charge_id,
                    "amount": subscription_price,
                    "currency": "PEN",
                    "created_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc),
                    "start_date": datetime.now(timezone.utc),
                    "end_date": datetime.now(timezone.utc) + timedelta(days=365 if billing_cycle == "yearly" else 30),
                    "payer_email": resource.get("email")
                }

                db.subscriptions.update_one(
                    {"user_id": user_id},
                    {"$set": subscription_doc},
                    upsert=True
                )

                logger.info(f"✓ Subscription created/updated for user {user_id}: {plan}")

        elif event_type == "charge.creation.failed":
            metadata = resource.get("metadata", {})
            user_id = metadata.get("user_id")
            logger.warning(f"Charge creation failed for user {user_id}")

        return JSONResponse(
            status_code=200,
            content={"status": "received"}
        )

    except json.JSONDecodeError:
        logger.error("Invalid JSON in webhook")
        return JSONResponse(status_code=400, content={"error": "Invalid JSON"})
    except Exception as e:
        logger.error(f"Error handling webhook: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})
