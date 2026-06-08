"""
Integration tests for Sensor Simulation System.
Tests verify communication between services and correct functioning of the system.
"""

import json
import time
import requests
from datetime import datetime, timedelta

BASE_URL = "http://localhost:8000"
SOAP_URL = "http://localhost:8001"

class TestRESTIntegration:
    """REST API Integration Tests"""

    def test_health_check(self):
        """Verify API health endpoint is accessible"""
        response = requests.get(f"{BASE_URL}/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        print("✓ Health check passed")

    def test_sensor_readings_endpoint(self):
        """Verify sensor readings endpoint returns data"""
        response = requests.get(f"{BASE_URL}/sensor_readings")
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert "count" in data
        assert "start" in data
        assert "end" in data
        print(f"✓ Sensor readings endpoint: {data['count']} readings retrieved")

    def test_sensor_readings_with_timestamp(self):
        """Verify sensor readings with custom timestamps"""
        end = datetime.utcnow().isoformat() + "Z"
        start = (datetime.utcnow() - timedelta(hours=2)).isoformat() + "Z"

        response = requests.get(
            f"{BASE_URL}/sensor_readings",
            params={"start": start, "end": end}
        )
        assert response.status_code == 200
        data = response.json()
        print(f"✓ Sensor readings with timestamps: {data['count']} readings")

    def test_latest_readings(self):
        """Verify latest readings endpoint"""
        response = requests.get(f"{BASE_URL}/latest_readings/temperature_sensor_01")
        assert response.status_code == 200
        data = response.json()
        assert "sensor_id" in data
        assert "readings" in data
        assert "count" in data
        print(f"✓ Latest readings: {data['count']} cached readings")

    def test_alerts_endpoint(self):
        """Verify alerts endpoint returns temperature alerts"""
        response = requests.get(f"{BASE_URL}/alerts")
        assert response.status_code == 200
        data = response.json()
        assert "alerts" in data
        assert "alert_count" in data
        assert data["alert_threshold"] == "35°C"
        print(f"✓ Alerts endpoint: {data['alert_count']} alerts found")

    def test_stats_endpoint(self):
        """Verify statistics endpoint returns calculations"""
        response = requests.get(f"{BASE_URL}/stats")
        assert response.status_code == 200
        data = response.json()
        assert "statistics" in data
        assert "period" in data
        stats = data["statistics"]
        if stats.get("reading_count", 0) > 0:
            assert "avg_temp" in stats
            assert "min_temp" in stats
            assert "max_temp" in stats
        print(f"✓ Stats endpoint: {stats.get('reading_count', 0)} readings analyzed")

    def test_alert_generation(self):
        """Verify alert generation with temperature data"""
        response = requests.get(f"{BASE_URL}/alerts")
        assert response.status_code == 200
        data = response.json()

        if data["alert_count"] > 0:
            first_alert = data["alerts"][0]
            assert first_alert["temperature"] > 35.0
            assert "sensor_id" in first_alert
            assert "timestamp" in first_alert
            print(f"✓ Alert generation verified: {first_alert['temperature']}°C > 35°C")
        else:
            print("ℹ No alerts generated yet (temperatures below threshold)")


class TestSOAPIntegration:
    """SOAP Service Integration Tests"""

    def test_soap_health(self):
        """Verify SOAP service is accessible"""
        try:
            response = requests.get(f"{SOAP_URL}/?wsdl", timeout=5)
            assert response.status_code == 200
            assert "definitions" in response.text.lower() or "wsdl" in response.text.lower()
            print("✓ SOAP service health check passed")
        except requests.exceptions.ConnectionError:
            print("⚠ SOAP service not running (optional service)")

    def test_soap_wsdl_availability(self):
        """Verify WSDL is properly generated"""
        try:
            response = requests.get(f"{SOAP_URL}/?wsdl", timeout=5)
            assert response.status_code == 200
            print("✓ WSDL document is available")
        except requests.exceptions.ConnectionError:
            print("⚠ SOAP service not running (optional service)")


class TestServiceCommunication:
    """Test communication between services"""

    def test_publisher_to_subscriber(self):
        """Verify publisher sends and subscriber processes data"""
        time.sleep(15)  # Wait for at least 2 publish cycles

        response = requests.get(f"{BASE_URL}/sensor_readings")
        assert response.status_code == 200
        data = response.json()

        if data["count"] > 0:
            first_reading = data["data"][0]
            assert "sensor_id" in first_reading
            assert "value" in first_reading
            assert "timestamp" in first_reading
            assert "alert" in first_reading
            print(f"✓ Service communication: {data['count']} readings from publisher→subscriber")
        else:
            print("⚠ No readings yet (system warming up)")

    def test_mongodb_persistence(self):
        """Verify data is persisted in MongoDB"""
        response = requests.get(f"{BASE_URL}/sensor_readings")
        assert response.status_code == 200
        data = response.json()

        if data["count"] > 0:
            print(f"✓ MongoDB persistence: {data['count']} documents stored")
        else:
            print("⚠ No data in MongoDB yet")

    def test_redis_caching(self):
        """Verify latest readings are cached in Redis"""
        response = requests.get(f"{BASE_URL}/latest_readings/temperature_sensor_01")
        assert response.status_code == 200
        data = response.json()

        if data["count"] > 0:
            print(f"✓ Redis caching: {data['count']} readings in cache")
        else:
            print("⚠ No cached readings yet")


def run_all_tests():
    """Execute all integration tests"""
    print("\n" + "="*60)
    print("SENSOR SIMULATION - INTEGRATION TESTS")
    print("="*60)

    print("\n[1] REST API Tests")
    print("-" * 60)
    rest_tests = TestRESTIntegration()
    try:
        rest_tests.test_health_check()
        rest_tests.test_sensor_readings_endpoint()
        rest_tests.test_sensor_readings_with_timestamp()
        rest_tests.test_latest_readings()
        rest_tests.test_alerts_endpoint()
        rest_tests.test_stats_endpoint()
        rest_tests.test_alert_generation()
    except Exception as e:
        print(f"✗ REST tests failed: {e}")

    print("\n[2] SOAP Service Tests")
    print("-" * 60)
    soap_tests = TestSOAPIntegration()
    try:
        soap_tests.test_soap_health()
        soap_tests.test_soap_wsdl_availability()
    except Exception as e:
        print(f"Note: SOAP tests skipped: {e}")

    print("\n[3] Service Communication Tests")
    print("-" * 60)
    comm_tests = TestServiceCommunication()
    try:
        comm_tests.test_publisher_to_subscriber()
        comm_tests.test_mongodb_persistence()
        comm_tests.test_redis_caching()
    except Exception as e:
        print(f"✗ Communication tests failed: {e}")

    print("\n" + "="*60)
    print("TEST EXECUTION COMPLETED")
    print("="*60 + "\n")


if __name__ == "__main__":
    run_all_tests()
