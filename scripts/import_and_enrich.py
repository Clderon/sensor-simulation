#!/usr/bin/env python3
"""
Script de Importación y Enriquecimiento de Datos
Importa CSV, enriquece con OpenWeatherMap, y genera datos simulados
"""

import csv
import json
import requests
from datetime import datetime, timedelta
import random
from pymongo import MongoClient
from typing import Dict, Any, List
import logging

# Configuración
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MONGO_URL = "mongodb://localhost:27017"
DB_NAME = "sensor_db"
CSV_PATH = r"C:\Users\luism\OneDrive\Desktop\Integracion\importacion.csv"

# OpenWeatherMap - Simulación (sin API real necesaria)
TINGO_MARIA_LAT = -9.3161
TINGO_MARIA_LON = -75.9881
LOCATION_ID = "TORRE_A"

class DataImporter:
    """Importa y enriquece datos de sensores"""

    def __init__(self):
        self.client = MongoClient(MONGO_URL)
        self.db = self.client[DB_NAME]
        self.readings_collection = self.db["sensor_readings"]
        self.metadata_collection = self.db["sensor_metadata"]

    def parse_dynamodb_json(self, json_str: str) -> Dict[str, Any]:
        """Convierte JSON formato DynamoDB a formato normal"""
        try:
            # Parse el string JSON
            data = json.loads(json_str)

            # Función recursiva para convertir formato DynamoDB
            def convert_dynamodb(obj):
                if isinstance(obj, dict):
                    # Si tiene una sola clave que es tipo DynamoDB
                    if len(obj) == 1:
                        key = list(obj.keys())[0]
                        value = obj[key]

                        if key == "S":  # String
                            return value
                        elif key == "N":  # Number
                            try:
                                if "." in str(value):
                                    return float(value)
                                return int(value)
                            except:
                                return float(value)
                        elif key == "BOOL":  # Boolean
                            return value
                        elif key == "M":  # Map
                            return convert_dynamodb(value)
                        elif key == "L":  # List
                            return [convert_dynamodb(item) for item in value]
                    else:
                        # Es un objeto normal, convierte cada valor
                        return {k: convert_dynamodb(v) for k, v in obj.items()}
                elif isinstance(obj, list):
                    return [convert_dynamodb(item) for item in obj]
                else:
                    return obj

            return convert_dynamodb(data)
        except Exception as e:
            logger.error(f"Error parseando JSON: {e}")
            return {}

    def simulate_weather_data(self, timestamp_ms: int) -> Dict[str, Any]:
        """Simula datos de OpenWeatherMap basado en el timestamp"""
        # Convertir timestamp a fecha
        timestamp_sec = timestamp_ms / 1000
        date = datetime.fromtimestamp(timestamp_sec)

        # Simular variaciones basadas en hora del día
        hour = date.hour

        # Patrones estacionales (Tingo María - Perú)
        base_wind_speed = 2.5 + (hour % 12) / 10  # Viento más fuerte en tarde
        wind_direction = (hour * 30) % 360  # Dirección variable
        base_pressure = 1013 + random.uniform(-2, 2)
        base_uvi = max(0, 6 + (hour - 12) * 0.5)  # Mayor UV al mediodía

        return {
            "viento_velocidad_ms": round(base_wind_speed + random.uniform(-0.5, 0.5), 2),
            "viento_direccion": round(wind_direction),
            "presion_hpa": round(base_pressure, 1),
            "uvi": round(max(0, base_uvi), 1),
            "origen": "simulado"
        }

    def enrich_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Enriquece un registro con datos meteorológicos"""

        # Agregar datos meteorológicos simulados
        if "timestamp_ms" in record:
            weather = self.simulate_weather_data(record["timestamp_ms"])
            record["meteorologia"] = weather

        # Agregar ubicación si no la tiene
        if "ubicacion_id" not in record:
            record["ubicacion_id"] = LOCATION_ID

        if "coordenadas" not in record:
            record["coordenadas"] = {
                "lat": TINGO_MARIA_LAT,
                "lon": TINGO_MARIA_LON
            }

        # Agregar metadatos
        record["importado_en"] = datetime.utcnow()
        record["fuente"] = "CSV + OpenWeatherMap_simulado"

        return record

    def import_csv(self):
        """Importa datos del CSV a MongoDB"""
        logger.info("Iniciando importación de CSV...")

        count = 0
        errors = 0

        try:
            with open(CSV_PATH, 'r', encoding='utf-8') as f:
                # Usar ; como delimitador
                reader = csv.DictReader(f, delimiter=';')

                for row in reader:
                    try:
                        # Parse el payload JSON
                        payload_json = row.get('payload', '{}')
                        parsed_data = self.parse_dynamodb_json(payload_json)

                        # Agregar datos del CSV
                        document = {
                            "dispositivo_id": row.get('dispositivo_id'),
                            "timestamp_ms": int(row.get('timestamp_ms', 0)),
                        }

                        # Merging con datos parseados
                        document.update(parsed_data)

                        # Enriquecer con meteorología
                        document = self.enrich_record(document)

                        # Insertar en MongoDB
                        self.readings_collection.insert_one(document)

                        count += 1
                        if count % 100 == 0:
                            logger.info(f"Importados {count} registros...")

                    except Exception as e:
                        logger.error(f"Error en fila {count}: {e}")
                        errors += 1
                        continue

        except Exception as e:
            logger.error(f"Error abriendo CSV: {e}")
            return

        logger.info(f"✓ Importación completada: {count} registros, {errors} errores")

        # Crear índices
        self._create_indexes()

    def _create_indexes(self):
        """Crea índices en MongoDB para optimizar queries"""
        logger.info("Creando índices...")

        self.readings_collection.create_index("timestamp_ms")
        self.readings_collection.create_index("dispositivo_id")
        self.readings_collection.create_index("ubicacion_id")
        self.readings_collection.create_index("estado.nivel_riesgo")
        self.readings_collection.create_index([("coordenadas", "2dsphere")])

        logger.info("✓ Índices creados")

    def save_metadata(self):
        """Guarda metadatos del sensor"""
        metadata = {
            "_id": "ESP32-thing",
            "ubicacion_id": LOCATION_ID,
            "ubicacion_nombre": "Torre A - Laboratorio",
            "coordenadas": {
                "lat": TINGO_MARIA_LAT,
                "lon": TINGO_MARIA_LON,
                "altitud_m": 656
            },
            "responsable": "Técnico Monitoreo",
            "area": "Campus UNAS"
        }

        self.metadata_collection.insert_one(metadata)
        logger.info("✓ Metadatos guardados")


class DataGenerator:
    """Genera datos simulados con variabilidad"""

    def __init__(self):
        self.client = MongoClient(MONGO_URL)
        self.db = self.client[DB_NAME]
        self.readings_collection = self.db["sensor_readings"]

    def generate_batch(self, count: int = 100, base_timestamp: int = None):
        """Genera lote de datos simulados con variabilidad"""

        logger.info(f"Generando {count} registros simulados...")

        records = []

        for i in range(count):
            # Timestamp actual (no futuro)
            timestamp = int(datetime.utcnow().timestamp() * 1000) - (i * 4000)

            # Datos base con variabilidad
            temperatura = round(random.uniform(25, 35) + random.gauss(0, 1), 1)
            humedad = round(random.uniform(40, 80) + random.gauss(0, 2), 1)

            # MQ2 (gas combustible) - variabilidad realista
            mq2_raw = random.randint(0, 4095)
            mq2_pct = round((mq2_raw / 4095) * 100)

            # MQ135 (calidad aire) - variabilidad realista
            mq135_raw = random.randint(0, 4095)
            mq135_pct = round((mq135_raw / 4095) * 100)

            # KY026 (detector de llama) - raro que dispare
            ky026_llama = random.random() < 0.05  # 5% de probabilidad
            ky026_ao = random.randint(0, 4095)

            # Lógica de alertas
            alerta_temp = temperatura > 35
            alerta_humedad = humedad < 30
            alerta_gas = mq2_pct > 50 or mq135_pct > 80
            alerta_critica = ky026_llama or (alerta_gas and (alerta_temp or alerta_humedad))

            # Nivel de riesgo
            if alerta_critica:
                nivel_riesgo = "CRITICO"
            elif alerta_gas or alerta_temp:
                nivel_riesgo = "ALERTA"
            elif alerta_humedad:
                nivel_riesgo = "PRECAUCION"
            else:
                nivel_riesgo = "NORMAL"

            # Meteorología simulada
            hour = (timestamp // (1000 * 3600)) % 24
            viento = round(2.5 + (hour % 12) / 10 + random.uniform(-0.5, 0.5), 2)
            presion = round(1013 + random.uniform(-2, 2), 1)

            record = {
                "dispositivo_id": "ESP32-thing",
                "timestamp_ms": timestamp,
                "ubicacion_id": LOCATION_ID,
                "coordenadas": {
                    "lat": TINGO_MARIA_LAT,
                    "lon": TINGO_MARIA_LON
                },
                "dht22": {
                    "temperatura_c": temperatura,
                    "humedad_pct": humedad,
                    "sensor_ok": True
                },
                "mq2": {
                    "valor_raw": mq2_raw,
                    "porcentaje": mq2_pct,
                    "alerta": alerta_gas
                },
                "mq135": {
                    "valor_raw": mq135_raw,
                    "porcentaje": mq135_pct,
                    "alerta": alerta_gas
                },
                "ky026": {
                    "valor_ao": ky026_ao,
                    "llama_do": ky026_llama,
                    "alerta": ky026_llama
                },
                "estado": {
                    "nivel_riesgo": nivel_riesgo,
                    "alerta_temperatura": alerta_temp,
                    "alerta_humedad": alerta_humedad,
                    "alerta_gas": alerta_gas,
                    "alerta_llama": ky026_llama,
                    "alerta_critica": alerta_critica
                },
                "meteorologia": {
                    "viento_velocidad_ms": viento,
                    "presion_hpa": presion,
                    "origen": "simulado"
                },
                "generado_en": datetime.utcnow(),
                "fuente": "simulador"
            }

            records.append(record)

        # Insertar en lotes
        if records:
            self.readings_collection.insert_many(records)
            logger.info(f"✓ {count} registros generados e insertados")

    def generate_continuous(self, duration_seconds: int = 60, batch_size: int = 10):
        """Genera datos continuamente (para pruebas)"""
        logger.info(f"Generando datos continuamente por {duration_seconds}s...")

        start_time = datetime.utcnow()
        batch_num = 0

        while (datetime.utcnow() - start_time).total_seconds() < duration_seconds:
            batch_timestamp = int(datetime.utcnow().timestamp() * 1000)
            self.generate_batch(batch_size, batch_timestamp)
            batch_num += 1

            # Esperar entre lotes (simular publicación cada 4 segundos)
            import time
            time.sleep(4 * batch_size / 1000)

        logger.info(f"✓ Generación completada: {batch_num} lotes")


def main():
    """Función principal"""

    print("\n" + "="*60)
    print("IMPORTADOR Y GENERADOR DE DATOS DE SENSORES")
    print("="*60 + "\n")

    # Paso 1: Importar CSV
    print("[1] Importando CSV...")
    importer = DataImporter()
    importer.import_csv()
    importer.save_metadata()

    # Paso 2: Generar datos simulados adicionales
    print("\n[2] Generando datos simulados...")
    generator = DataGenerator()

    # Generar 500 registros simulados como ejemplo
    generator.generate_batch(500)

    # Opción: generar continuamente (comentar si no se necesita)
    # generator.generate_continuous(duration_seconds=30, batch_size=5)

    print("\n" + "="*60)
    print("✓ IMPORTACIÓN Y GENERACIÓN COMPLETADA")
    print("="*60)
    print("\nVerifica los datos en MongoDB:")
    print("  - Base de datos: sensor_db")
    print("  - Colecciones: sensor_readings, sensor_metadata")
    print("\n")


if __name__ == "__main__":
    main()
