"""
Servicio de alertas por WhatsApp usando Twilio
"""

import os
import logging
from twilio.rest import Client

logger = logging.getLogger(__name__)

# Configuración Twilio
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_NUMBER = os.getenv("TWILIO_WHATSAPP_NUMBER")
TWILIO_RECIPIENT_NUMBER = os.getenv("TWILIO_RECIPIENT_NUMBER")

# Inicializar cliente Twilio
try:
    if TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN:
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        logger.info("✓ Twilio client inicializado")
    else:
        client = None
        logger.warning("⚠️ Twilio no configurado (credenciales faltantes)")
except Exception as e:
    client = None
    logger.error(f"Error inicializando Twilio: {e}")


def send_whatsapp_alert(titulo: str, mensaje: str, datos: dict = None):
    """Envía alerta por WhatsApp usando Twilio"""

    if not client:
        logger.warning("Twilio no disponible, alerta no enviada")
        return False

    try:
        # Formato del mensaje
        full_message = f"🚨 {titulo}\n\n{mensaje}"

        if datos:
            full_message += f"\n\n📊 Detalles:\n"
            for key, value in datos.items():
                full_message += f"• {key}: {value}\n"

        logger.info(f"DEBUG: Intentando enviar WhatsApp a {TWILIO_RECIPIENT_NUMBER}")
        logger.info(f"DEBUG: Desde {TWILIO_WHATSAPP_NUMBER}")

        # Enviar por WhatsApp
        result = client.messages.create(
            from_=f"whatsapp:{TWILIO_WHATSAPP_NUMBER}",
            to=f"whatsapp:{TWILIO_RECIPIENT_NUMBER}",
            body=full_message
        )

        logger.info(f"✓ Alerta WhatsApp enviada (SID: {result.sid})")
        logger.info(f"DEBUG: Status: {result.status}")
        return True

    except Exception as e:
        logger.error(f"Error enviando WhatsApp: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return False


def send_critical_alert(temperatura: float, humedad: float, gas: int, llama: bool, riesgo: str):
    """Envía alerta crítica cuando Risk = CRITICO"""

    titulo = "ALERTA CRÍTICA - POSIBLE INCENDIO"
    mensaje = f"Nivel de riesgo: {riesgo}\n\n⚠️ Condiciones críticas detectadas"

    datos = {
        "Temperatura": f"{temperatura}°C",
        "Humedad": f"{humedad}%",
        "Gas detectado": f"{gas}%",
        "Llama": "Sí ⚠️" if llama else "No",
        "Ubicación": "TORRE_A"
    }

    return send_whatsapp_alert(titulo, mensaje, datos)
