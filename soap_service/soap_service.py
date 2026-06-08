import logging
from datetime import datetime

from pymongo import MongoClient
from spyne import Application, rpc, ServiceBase, Unicode, Float, Boolean
from spyne.protocol.soap import Soap11
from spyne.server.wsgi import WsgiApplication

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MONGO_URI = "mongodb://sensor-simulation-mongodb-1/sensor_data"
TEMPERATURE_ALERT_THRESHOLD = 35.0

try:
    mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    mongo_client.server_info()
    db = mongo_client["sensor_data"]
    alerts_collection = db["alerts"]
    readings_collection = db["readings"]
    logger.info("SOAP Service: MongoDB connection successful")
except Exception as e:
    logger.error(f"SOAP Service: Failed to connect to MongoDB: {e}")
    alerts_collection = None
    readings_collection = None


class AlertService(ServiceBase):
    """SOAP Web Service for Alert Management"""

    @rpc(Unicode, Float, Unicode, _returns=Unicode)
    def RegisterAlert(ctx, sensor_id, temperature, timestamp):
        """
        Register a temperature alert in the system.

        Args:
            sensor_id: Unique sensor identifier
            temperature: Temperature reading in Celsius
            timestamp: ISO 8601 timestamp

        Returns:
            Status message with alert ID
        """
        try:
            if not alerts_collection:
                return "ERROR: Database connection unavailable"

            if temperature <= TEMPERATURE_ALERT_THRESHOLD:
                return f"INFO: Temperature {temperature}°C is within normal range"

            alert_doc = {
                "sensor_id": sensor_id,
                "temperature": temperature,
                "threshold": TEMPERATURE_ALERT_THRESHOLD,
                "timestamp": timestamp,
                "registered_at": datetime.utcnow().isoformat() + "Z",
                "source": "SOAP_Service"
            }

            result = alerts_collection.insert_one(alert_doc)
            alert_id = str(result.inserted_id)
            logger.warning(
                f"SOAP Alert Registered: Sensor={sensor_id}, "
                f"Temperature={temperature}°C, AlertID={alert_id}"
            )
            return f"SUCCESS: Alert registered with ID {alert_id}"

        except Exception as e:
            logger.error(f"Error registering alert: {e}")
            return f"ERROR: {str(e)}"

    @rpc(Unicode, _returns=Unicode)
    def GetAlertStatus(ctx, sensor_id):
        """
        Get the count of active alerts for a sensor.

        Args:
            sensor_id: Sensor identifier

        Returns:
            Status information with alert count
        """
        try:
            if not alerts_collection:
                return "ERROR: Database connection unavailable"

            alert_count = alerts_collection.count_documents(
                {"sensor_id": sensor_id}
            )
            return f"Sensor {sensor_id} has {alert_count} registered alerts"

        except Exception as e:
            logger.error(f"Error getting alert status: {e}")
            return f"ERROR: {str(e)}"

    @rpc(Unicode, _returns=Unicode)
    def GetHealthStatus(ctx):
        """Check SOAP service health status"""
        try:
            if alerts_collection and readings_collection:
                return "SOAP Service is healthy and connected to database"
            else:
                return "SOAP Service is running but database connection is unavailable"
        except Exception as e:
            return f"SOAP Service error: {str(e)}"


application = Application(
    [AlertService],
    tns='sensor.simulation.soap.service',
    in_protocol=Soap11(validator='lxml'),
    out_protocol=Soap11()
)

wsgi_application = WsgiApplication(application)

if __name__ == '__main__':
    import logging
    from wsgiref.simple_server import make_server

    logging.getLogger('spyne.protocol.xml').setLevel(logging.DEBUG)

    server = make_server('0.0.0.0', 8001, wsgi_application)
    logger.info("SOAP Service started on http://0.0.0.0:8001")
    logger.info("WSDL available at http://0.0.0.0:8001/?wsdl")
    server.serve_forever()
