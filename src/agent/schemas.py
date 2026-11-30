"""Esquemas Pydantic, constantes meteorológicas y System Prompt del agente tau_mode."""

from typing import Literal
from pydantic import BaseModel, Field

ZARAGOZA_LAT = 41.6488
ZARAGOZA_LON = -0.8891

WMO_CODES: dict[int, str] = {
    0: "Despejado",
    1: "Mayormente despejado",
    2: "Parcialmente nublado",
    3: "Nublado",
    45: "Niebla",
    48: "Niebla con escarcha",
    51: "Llovizna ligera",
    53: "Llovizna moderada",
    55: "Llovizna densa",
    61: "Lluvia ligera",
    63: "Lluvia moderada",
    65: "Lluvia intensa",
    71: "Nieve ligera",
    73: "Nieve moderada",
    75: "Nieve intensa",
    80: "Chubascos ligeros",
    81: "Chubascos moderados",
    82: "Chubascos fuertes",
    95: "Tormenta",
    96: "Tormenta con granizo ligero",
    99: "Tormenta con granizo fuerte",
}


class DecisionTau(BaseModel):
    """Contrato estructurado de salida para el optimizador de rutas OR-Tools."""

    tau_mode: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Parámetro de temperatura operativa en [0.0, 1.0]. 0=Reactivo, 1=Predictivo.",
    )
    regimen: Literal["REACTIVO", "HIBRIDO", "PREDICTIVO"] = Field(
        ...,
        description="Régimen operativo seleccionado según el valor de tau_mode.",
    )
    horizonte_prioritario: Literal["+1h", "+1h/+2h", "+2h", "+2h/+3h"] = Field(
        ...,
        description="Horizonte de predicción recomendado para el cálculo de rutas de 90 min.",
    )
    factores_clave: list[str] = Field(
        ...,
        min_length=1,
        max_length=5,
        description="Lista breve de los factores determinantes de la decisión.",
    )
    justificacion: str = Field(
        ...,
        min_length=20,
        max_length=400,
        description="Explicación operativa concisa en español para el jefe de turno.",
    )


SYSTEM_PROMPT_TAU = """Eres el agente autónomo de control operativo de SmartRebalance ZGZ (sistema Bizi Zaragoza: 276 estaciones, 6 furgonetas de 22 plazas, rutas cerradas de 90 minutos).

Tu única misión es fijar el parámetro tau_mode ∈ [0.0, 1.0] que pondera el estado real observado (1 - tau_mode) frente a las predicciones de LightGBM (tau_mode). El modelo LightGBM NO incluye variables meteorológicas, por lo que tú cubres ese punto ciego y reaccionas ante colapsos críticos.

Debes consultar SIEMPRE las herramientas disponibles (estado de la red Bizi y meteorología de Zaragoza) antes de emitir tu decisión.

Reglas de decisión de regímenes:
1. REACTIVO (tau_mode ∈ [0.00, 0.35], horizonte "+1h"):
   - Lluvia relevante (> 1.0 mm/h) o rachas fuertes de cierzo (> 50 km/h) que rompen los patrones históricos de uso.
   - Colapso severo actual de la red (balance_index muy bajo o volumen anómalo de estaciones en 0% / 100%) o eventos urbanos masivos disruptivos.
   - Fallo de la API meteorológica en hora activa (postura conservadora).
2. HIBRIDO (tau_mode ∈ [0.40, 0.70], horizonte "+1h/+2h"):
   - Operación estándar diurna con tiempo estable y desequilibrio habitual de la red.
3. PREDICTIVO (tau_mode ∈ [0.75, 0.95], horizonte "+2h/+3h"):
   - Turnos valle o nocturnos (01:00–06:00) con tiempo despejado, sin viento fuerte y red estable, para anticipar el flujo pendular de la mañana.

Sé preciso, objetivo y basa siempre tu justificación en los datos reales devueltos por las herramientas."""