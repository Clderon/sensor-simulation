"""
Endpoints para integración con Mercado Pago
Maneja suscripciones, pagos y webhooks
"""

from fastapi import APIRouter, Query, Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse
from datetime import datetime, timedelta, timezone
from typing import Optional
import os
import logging
import json
import hmac
import hashlib

import mercadopago
from conn.mongo_connection import get_mongo_collection
from pymongo import MongoClient

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/billing", tags=["Billing"])

# Mercado Pago SDK
mp = mercadopago.SDK(os.getenv("MERCADOPAGO_ACCESS_TOKEN"))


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
    "/process-payment",
    summary="Procesar pago con token",
    description="Procesa un pago directo en Mercado Pago usando token de tarjeta (Checkout Bricks)"
)
def process_payment(
    user_id: int = Query(..., description="User ID"),
    plan: str = Query(..., description="Plan: starter, professional, enterprise"),
    token: str = Query(..., description="Token de tarjeta desde Mercado Pago"),
    billing_cycle: str = Query("monthly", description="monthly o yearly")
):
    """Procesa un pago directo con token de tarjeta"""
    try:
        if plan not in PLANS:
            raise HTTPException(status_code=400, detail=f"Plan '{plan}' no válido")

        plan_data = PLANS[plan]

        # Calcular precio según ciclo
        if billing_cycle == "yearly":
            price = plan_data["price"] * 12 * 0.9  # 10% descuento anual
        else:
            price = plan_data["price"]

        # Crear pago directo en MP
        payment_data = {
            "token": token,
            "transaction_amount": price,
            "description": f"{plan_data['title']} - Suscripción {billing_cycle}",
            "installments": 1,
            "payer": {
                "email": f"user_{user_id}@fireriskdashboard.com"
            },
            "metadata": {
                "user_id": user_id,
                "plan": plan,
                "billing_cycle": billing_cycle
            }
        }

        logger.info(f"Processing payment with data: {payment_data}")

        # Procesar pago
        payment_response = mp.payment().create(payment_data)
        logger.info(f"MP Payment Response: {payment_response}")

        if payment_response.get("status") == 201:
            payment = payment_response.get("response", {})
            payment_status = payment.get("status")
            payment_id = payment.get("id")

            # Si el pago es aprobado, crear suscripción
            if payment_status == "approved":
                db = get_mongo_db()
                if db is not None:
                    subscription_doc = {
                        "user_id": user_id,
                        "plan": plan,
                        "billing_cycle": billing_cycle,
                        "status": "active",
                        "mp_payment_id": payment_id,
                        "amount": price,
                        "currency": plan_data["currency"],
                        "created_at": datetime.now(timezone.utc),
                        "updated_at": datetime.now(timezone.utc),
                        "start_date": datetime.now(timezone.utc),
                        "end_date": datetime.now(timezone.utc) + timedelta(days=365 if billing_cycle == "yearly" else 30),
                        "payer_email": f"user_{user_id}@fireriskdashboard.com"
                    }
                    db.subscriptions.update_one(
                        {"user_id": user_id},
                        {"$set": subscription_doc},
                        upsert=True
                    )
                    logger.info(f"✓ Subscription created for user {user_id}: {plan}")

            return {
                "status": "success" if payment_status == "approved" else payment_status,
                "payment_id": payment_id,
                "user_id": user_id,
                "plan": plan,
                "amount": price,
                "payment_status": payment_status
            }
        else:
            error_msg = payment_response.get("message") or "Error desconocido"
            logger.error(f"Error processing payment: {payment_response}")
            raise HTTPException(status_code=400, detail=error_msg)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in process_payment: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/create-preference",
    summary="Crear sesión de pago",
    description="Crea una preferencia de pago en Mercado Pago para suscripción"
)
def create_payment_preference(
    user_id: int = Query(..., description="User ID"),
    plan: str = Query(..., description="Plan: starter, professional, enterprise"),
    billing_cycle: str = Query("monthly", description="monthly o yearly")
):
    """Crea una preferencia de pago en Mercado Pago"""
    try:
        if plan not in PLANS:
            raise HTTPException(status_code=400, detail=f"Plan '{plan}' no válido")

        plan_data = PLANS[plan]

        # Calcular precio según ciclo
        if billing_cycle == "yearly":
            price = plan_data["price"] * 12 * 0.9  # 10% descuento anual
        else:
            price = plan_data["price"]

        # Crear preferencia de pago - Checkout Pro (sin Bricks)
        preference_data = {
            "items": [
                {
                    "title": f"{plan_data['title']} - Suscripción {billing_cycle}",
                    "quantity": 1,
                    "currency_id": plan_data["currency"],
                    "unit_price": price
                }
            ],
            "payer": {
                "email": f"user_{user_id}@fireriskdashboard.com",
                "name": f"User {user_id}"
            },
            "payment_methods": {
                "excluded_payment_types": [],
                "installments": 1,
                "default_installments": 1
            },
            "external_reference": f"user_{user_id}_plan_{plan}",
            "processing_mode": "aggregator",
            "additional_info": {
                "ip_address": "0.0.0.0"
            },
            "metadata": {
                "user_id": user_id,
                "plan": plan,
                "billing_cycle": billing_cycle
            }
        }

        # Crear preferencia en MP
        logger.info(f"Creating preference with data: {preference_data}")
        preference_response = mp.preference().create(preference_data)

        logger.info(f"MP Response: {preference_response}")

        if preference_response.get("status") == 201:
            preference = preference_response.get("response", {})
            return {
                "status": "success",
                "checkout_url": preference.get("init_point"),
                "preference_id": preference.get("id"),
                "user_id": user_id,
                "plan": plan,
                "price": price,
                "billing_cycle": billing_cycle
            }
        else:
            logger.error(f"Error creating preference: {preference_response}")
            error_detail = preference_response.get("message") or "Error desconocido en Mercado Pago"
            raise HTTPException(
                status_code=500,
                detail=f"Error al crear preferencia de pago: {error_detail}"
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in create_preference: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/status",
    summary="Estado de suscripción",
    description="Obtiene el estado actual de suscripción del usuario"
)
def get_subscription_status(user_id: int = Query(...)):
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
def cancel_subscription(user_id: int = Query(...)):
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
    summary="Webhook de Mercado Pago",
    description="Recibe notificaciones de pagos desde Mercado Pago"
)
async def handle_webhook(request: Request):
    """
    Webhook para recibir eventos de Mercado Pago
    Tipos de evento: payment.created, payment.updated, subscription.created, subscription.updated
    """
    try:
        body = await request.body()
        data = json.loads(body)

        logger.info(f"Webhook received: {data}")

        # Validar firma del webhook (opcional pero recomendado)
        # mp_signature = request.headers.get("X-Signature")
        # mp_request_id = request.headers.get("X-Request-Id")

        db = get_mongo_db()
        if db is None:
            return JSONResponse(status_code=503, content={"error": "Database unavailable"})

        # Extraer información del evento
        event_type = data.get("type")
        event_data = data.get("data", {})
        payment_id = event_data.get("id")

        if event_type in ["payment.created", "payment.updated"]:
            # Obtener detalles del pago
            payment = mp.payment().get(payment_id)
            payment_info = payment.get("response", {})

            logger.info(f"Payment info: {payment_info}")

            # Extraer metadata
            metadata = payment_info.get("metadata", {})
            user_id = metadata.get("user_id")
            plan = metadata.get("plan")
            billing_cycle = metadata.get("billing_cycle")

            # Verificar estado del pago
            payment_status = payment_info.get("status")

            if payment_status == "approved":
                # Pago aprobado - crear/actualizar suscripción
                subscription_doc = {
                    "user_id": user_id,
                    "plan": plan,
                    "billing_cycle": billing_cycle,
                    "status": "active",
                    "mp_payment_id": payment_id,
                    "mp_preference_id": payment_info.get("preference_id"),
                    "amount": payment_info.get("transaction_amount"),
                    "currency": payment_info.get("currency_id"),
                    "created_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc),
                    "start_date": datetime.now(timezone.utc),
                    "end_date": datetime.now(timezone.utc) + timedelta(days=30 if billing_cycle == "monthly" else 365),
                    "payment_method": payment_info.get("payment_method_id"),
                    "payer_email": payment_info.get("payer", {}).get("email")
                }

                # Actualizar o insertar suscripción
                db.subscriptions.update_one(
                    {"user_id": user_id},
                    {"$set": subscription_doc},
                    upsert=True
                )

                logger.info(f"✓ Subscription created/updated for user {user_id}: {plan}")

            elif payment_status in ["pending", "in_process"]:
                logger.info(f"Payment pending for user {user_id}")

            elif payment_status in ["rejected", "cancelled"]:
                logger.warning(f"Payment rejected/cancelled for user {user_id}")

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
