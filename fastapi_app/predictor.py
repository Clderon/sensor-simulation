"""
Modelo predictivo para análisis de riesgo de incendio
Usa Random Forest con datos históricos de sensores
"""

import logging
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
import joblib
import os
from datetime import datetime, timedelta
from conn.mongo_connection import get_mongo_collection

logger = logging.getLogger(__name__)

MODEL_PATH = "/tmp/fire_risk_model.pkl"
SCALER_PATH = "/tmp/fire_risk_scaler.pkl"

class FireRiskPredictor:
    def __init__(self):
        self.model = None
        self.scaler = None
        try:
            self.load_or_train_model()
        except Exception as e:
            logger.error(f"Error inicializando predictor: {e}")
            # Crear modelo dummy si falla
            self.model = RandomForestClassifier(n_estimators=10, random_state=42)
            self.scaler = StandardScaler()

    def load_or_train_model(self):
        """Carga modelo entrenado o entrena uno nuevo"""
        if os.path.exists(MODEL_PATH) and os.path.exists(SCALER_PATH):
            try:
                self.model = joblib.load(MODEL_PATH)
                self.scaler = joblib.load(SCALER_PATH)
                logger.info("✓ Modelo predictivo cargado desde caché")
                return
            except Exception as e:
                logger.warning(f"Error cargando modelo caché: {e}")

        # Entrenar modelo nuevo
        self.train_model()

    def get_training_data(self):
        """Obtiene datos de MongoDB para entrenar"""
        try:
            collection = get_mongo_collection()

            # Últimos 1000 registros
            docs = list(collection.find({}).sort("timestamp_ms", -1).limit(1000))

            if len(docs) < 100:
                logger.warning(f"Pocos datos para entrenar: {len(docs)} registros")
                return None

            # Extraer features
            data = []
            for doc in docs:
                try:
                    features = {
                        'temp': doc.get('dht22', {}).get('temperatura_c', 0),
                        'humedad': doc.get('dht22', {}).get('humedad_pct', 0),
                        'mq2': doc.get('mq2', {}).get('porcentaje', 0),
                        'mq135': doc.get('mq135', {}).get('porcentaje', 0),
                        'ky026': int(doc.get('ky026', {}).get('llama_do', False)),
                        'riesgo': doc.get('estado', {}).get('nivel_riesgo', 'NORMAL'),
                        'critica': int(doc.get('estado', {}).get('alerta_critica', False))
                    }
                    data.append(features)
                except:
                    continue

            if not data:
                return None

            df = pd.DataFrame(data)

            # Target: es CRITICO?
            df['target'] = (df['riesgo'] == 'CRITICO').astype(int)

            return df

        except Exception as e:
            logger.error(f"Error obteniendo datos de entrenamiento: {e}")
            return None

    def train_model(self):
        """Entrena modelo Random Forest"""
        try:
            df = self.get_training_data()

            if df is None or len(df) < 50:
                logger.warning("Datos insuficientes para entrenar modelo")
                # Modelo dummy
                self.model = RandomForestClassifier(n_estimators=10, random_state=42)
                self.scaler = StandardScaler()
                return

            # Features
            features = ['temp', 'humedad', 'mq2', 'mq135', 'ky026']
            X = df[features].fillna(0)
            y = df['target']

            # Normalizar
            self.scaler = StandardScaler()
            X_scaled = self.scaler.fit_transform(X)

            # Entrenar
            self.model = RandomForestClassifier(
                n_estimators=50,
                max_depth=10,
                random_state=42,
                class_weight='balanced'
            )
            self.model.fit(X_scaled, y)

            # Guardar
            joblib.dump(self.model, MODEL_PATH)
            joblib.dump(self.scaler, SCALER_PATH)

            logger.info(f"✓ Modelo entrenado con {len(df)} registros")

            # Feature importance
            importance = dict(zip(features, self.model.feature_importances_))
            logger.info(f"  Importancia features: {importance}")

        except Exception as e:
            logger.error(f"Error entrenando modelo: {e}")

    def predict_risk(self, temperatura, humedad, mq2, mq135, ky026_value):
        """Predice riesgo de incendio (0-100%)"""
        try:
            if self.model is None or self.scaler is None:
                return 50  # Default

            # Normalizar entrada
            X = np.array([[temperatura, humedad, mq2, mq135, ky026_value]])
            X_scaled = self.scaler.transform(X)

            # Predecir probabilidad
            proba = self.model.predict_proba(X_scaled)[0]
            risk_percentage = int(proba[1] * 100)  # Probabilidad de CRITICO

            return risk_percentage

        except Exception as e:
            logger.error(f"Error en predicción: {e}")
            return 50

    def get_recommendation(self, risk_percentage, estado):
        """Retorna recomendación basada en riesgo"""
        if risk_percentage >= 80:
            return "🚨 ALERTA CRÍTICA: Desaloja el área inmediatamente"
        elif risk_percentage >= 60:
            return "⚠️ RIESGO ALTO: Prepara planes de evacuación"
        elif risk_percentage >= 40:
            return "⚡ RIESGO MODERADO: Aumenta vigilancia"
        elif risk_percentage >= 20:
            return "⚠️ RIESGO BAJO: Mantén monitoreo"
        else:
            return "✓ Condiciones normales"


# Instancia global
predictor = FireRiskPredictor()
