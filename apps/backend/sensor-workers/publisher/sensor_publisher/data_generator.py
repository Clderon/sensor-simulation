import random
import math
import time
from datetime import datetime
from typing import Dict, List, Optional

class NodeDataGenerator:
    """Generador de datos independiente para cada nodo con variabilidad coherente"""

    def __init__(self):
        # Estado de cada nodo (último valor, para mantener continuidad)
        self.node_states = {
            1: {"co2": 420, "temp": 22.0, "humidity": 65, "gas": "Low", "trend": 0, "fire_event": None},
            2: {"co2": 435, "temp": 23.0, "humidity": 62, "gas": "Low", "trend": 0, "fire_event": None},
            3: {"co2": 450, "temp": 24.0, "humidity": 60, "gas": "Low", "trend": 0, "fire_event": None},
            4: {"co2": 450, "temp": 26.0, "humidity": 55, "gas": "Low", "trend": 0, "fire_event": None},
            5: {"co2": 430, "temp": 25.0, "humidity": 60, "gas": "Low", "trend": 0, "fire_event": None},
            6: {"co2": 480, "temp": 25.0, "humidity": 58, "gas": "Low", "trend": 0, "fire_event": None},
        }

        # Configuración base de cada nodo (línea base)
        self.node_config = {
            1: {"co2_base": 420, "temp_base": 22, "co2_range": 8, "temp_range": 1.5},
            2: {"co2_base": 435, "temp_base": 23, "co2_range": 8, "temp_range": 1.5},
            3: {"co2_base": 450, "temp_base": 24, "co2_range": 10, "temp_range": 2},
            4: {"co2_base": 450, "temp_base": 26, "co2_range": 10, "temp_range": 2},
            5: {"co2_base": 430, "temp_base": 25, "co2_range": 8, "temp_range": 1.5},
            6: {"co2_base": 480, "temp_base": 25, "co2_range": 12, "temp_range": 2},
        }

    def initiate_fire_event(self, node_id: int, duration_seconds: int = 600):
        """Inicia un evento de fuego exponencial en un nodo (ISO 834 model)"""
        if node_id not in self.node_states:
            raise ValueError(f"Node ID {node_id} not found")

        config = self.node_config[node_id]
        self.node_states[node_id]["fire_event"] = {
            "start_time": time.time(),
            "duration": duration_seconds,
            "temp_base": config["temp_base"],
            "max_temp": config["temp_base"] + 50  # 50°C above baseline
        }

    def _apply_fire_event(self, node_id: int, state: Dict, config: Dict) -> float:
        """Aplica modelo exponencial de fuego a la temperatura. Retorna nueva temperatura."""
        fire_event = state.get("fire_event")
        if not fire_event:
            return state["temp"]

        elapsed = time.time() - fire_event["start_time"]
        duration = fire_event["duration"]
        temp_base = fire_event["temp_base"]
        max_temp = fire_event["max_temp"]

        # Si el evento expiró, limpiar y retornar temperatura normal
        if elapsed >= duration:
            state["fire_event"] = None
            return state["temp"]

        # Fases del fuego (ISO 834 inspired)
        growth_phase = duration * 0.15  # 15% = fase de crecimiento (~90s para 600s)
        stable_phase = duration * 0.50  # 50% = fase estable
        decay_start = growth_phase + stable_phase

        if elapsed < growth_phase:
            # Fase de crecimiento: modelo exponencial
            # T(t) = T_base + ΔT × (e^(k×t) - 1)
            progress = elapsed / growth_phase
            k = 3.0  # Coeficiente de crecimiento
            temp_increase = (max_temp - temp_base) * (math.exp(k * progress) - 1) / (math.exp(k) - 1)
            return round(temp_base + temp_increase + random.gauss(0, 0.5), 1)

        elif elapsed < decay_start:
            # Fase estable: mantener temp alta ±2°C
            return round(max_temp + random.gauss(0, 1.5), 1)

        else:
            # Fase de decaimiento: baja gradualmente
            decay_elapsed = elapsed - decay_start
            decay_duration = duration - decay_start
            decay_progress = decay_elapsed / decay_duration
            temp_drop = (max_temp - temp_base) * decay_progress
            return round(max_temp - temp_drop + random.gauss(0, 0.5), 1)

    def generate_node_data(self, node_id: int) -> Dict:
        """
        Genera datos coherentes para un nodo específico.
        Mantiene continuidad: el nuevo valor varía poco respecto al anterior.

        Args:
            node_id: ID del nodo (1-6)

        Returns:
            Dict con datos del nodo: {node_id, co2, temp, humidity, gas, timestamp}
        """

        if node_id not in self.node_states:
            raise ValueError(f"Node ID {node_id} not found")

        state = self.node_states[node_id]
        config = self.node_config[node_id]

        # Chequear si hay evento de fuego activo
        if state.get("fire_event"):
            new_temp = self._apply_fire_event(node_id, state, config)
            # CO2 también sube durante fuego
            new_co2 = config["co2_base"] + 300 + random.gauss(0, 20)
        else:
            # Pequeño cambio aleatorio pero coherente (ruido gaussiano)
            co2_change = random.gauss(0, config["co2_range"] / 4)  # σ = range/4
            temp_change = random.gauss(0, config["temp_range"] / 4)

            # Agregar tendencia suave (drift lento)
            trend_effect = state["trend"] * 2  # tendencia afecta lentamente

            # Nuevo valor = anterior + cambio + tendencia
            new_co2 = state["co2"] + co2_change + trend_effect
            new_temp = state["temp"] + temp_change + (trend_effect / 10)

            # Limitar a rango permitido (nunca salir mucho de la base)
            new_co2 = max(
                config["co2_base"] - config["co2_range"],
                min(config["co2_base"] + config["co2_range"], new_co2)
            )
            new_temp = max(
                config["temp_base"] - config["temp_range"],
                min(config["temp_base"] + config["temp_range"], new_temp)
            )

        # Humedad correlacionada ligeramente con temperatura
        new_humidity = state["humidity"] + random.gauss(0, 2)
        new_humidity = max(40, min(80, new_humidity))

        # Clasificación de gas según CO2
        if new_co2 < 500:
            gas_level = "Low"
        elif new_co2 < 700:
            gas_level = "Medium"
        else:
            gas_level = "High"

        # Cambiar tendencia ocasionalmente (cada ~20 lecturas)
        if random.random() < 0.05:
            state["trend"] = random.choice([-1, 0, 0, 0, 1])

        # Actualizar estado del nodo
        state["co2"] = round(new_co2, 1)
        state["temp"] = round(new_temp, 1)
        state["humidity"] = round(new_humidity, 1)
        state["gas"] = gas_level

        # Calcular nivel de riesgo basado en valores
        if state["temp"] > 40 or state["co2"] > 750:
            nivel_riesgo = "CRITICO"
        elif state["temp"] > 35 or state["co2"] > 600:
            nivel_riesgo = "ALERTA"
        elif state["temp"] > 30 or state["co2"] > 500:
            nivel_riesgo = "PRECAUCION"
        else:
            nivel_riesgo = "NORMAL"

        # Crear payload en formato antiguo (compatible con Grafana)
        payload = {
            "node_id": node_id,
            "dispositivo_id": f"ESP32-Nodo{node_id}",
            "ubicacion_id": f"NODO_{node_id}",
            "coordenadas": {
                "lat": [-11.90, -11.95, -12.05, -12.10, -12.20, -12.15][node_id - 1],
                "lon": [-77.15, -76.95, -77.05, -77.20, -77.00, -76.85][node_id - 1]
            },
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "dht22": {
                "temperatura_c": state["temp"],
                "humedad_pct": state["humidity"],
                "sensor_ok": True
            },
            "mq2": {
                "valor_raw": int(state["co2"] * 2),
                "porcentaje": int((state["co2"] / 1000) * 100),
                "alerta": state["co2"] > 600
            },
            "mq135": {
                "valor_raw": int(state["co2"] * 1.5),
                "porcentaje": int((state["co2"] / 1000) * 100),
                "alerta": state["co2"] > 600
            },
            "ky026": {
                "valor_ao": int(200 + (state["temp"] * 10)),
                "llama_do": state["temp"] > 40,
                "alerta": state["temp"] > 40
            },
            "estado": {
                "nivel_riesgo": nivel_riesgo,
                "alerta_temperatura": state["temp"] > 35,
                "alerta_humedad": state["humidity"] < 30,
                "alerta_gas": state["co2"] > 600,
                "alerta_llama": state["temp"] > 40,
                "alerta_critica": state["temp"] > 40 or state["co2"] > 750
            },
            "meteorologia": {
                "viento_velocidad_ms": round(2.5 + random.gauss(0, 0.5), 2),
                "presion_hpa": round(1013.0 + random.gauss(0, 1), 1),
                "origen": "Simulado-Nodo"
            },
            "fuente": "ESP32-simulador"
        }

        return payload

    def generate_all_nodes(self) -> List[Dict]:
        """
        Genera datos para todos los 6 nodos.

        Returns:
            Lista de 6 payloads, uno por nodo
        """
        return [self.generate_node_data(node_id) for node_id in range(1, 7)]


# Instancia global
generator = NodeDataGenerator()


def get_node_data(node_id: int) -> Dict:
    """Obtiene datos de un nodo específico"""
    return generator.generate_node_data(node_id)


def get_all_nodes_data() -> List[Dict]:
    """Obtiene datos de todos los nodos"""
    return generator.generate_all_nodes()
