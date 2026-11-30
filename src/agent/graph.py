"""Orquestación LangGraph, fallback determinista y trazabilidad LLMOps para tau_mode."""

from __future__ import annotations

import json
import logging
import operator
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Optional, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode

from agent.schemas import DecisionTau, SYSTEM_PROMPT_TAU
from agent.tools import build_agent_tools

logger = logging.getLogger(__name__)


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]
    timestamp_objetivo: str
    contexto_extra: str
    decision: Optional[dict[str, Any]]
    fuente_decision: str
    iteraciones_tools: int


def calcular_fallback_determinista(error_msg: str) -> DecisionTau:
    """Red de seguridad determinista si falla el LLM para no bloquear OR-Tools."""
    return DecisionTau(
        tau_mode=0.50,
        regimen="HIBRIDO",
        horizonte_prioritario="+1h/+2h",
        factores_clave=["Fallback determinista", "Operación estándar de respaldo"],
        justificacion=(
            f"[FALLBACK DETERMINISTA] Fallo del modelo ({error_msg}). "
            "Se aplica tau_mode neutro (0.50) para mantener operación estable sin bloquear OR-Tools."
        ),
    )


def _log_decision_llmops(
    log_path: Path,
    timestamp_objetivo: str,
    contexto_extra: str,
    decision: dict[str, Any],
    fuente_decision: str,
    latencia_seg: float,
) -> None:
    """Persiste cada decisión autónoma en JSONL para auditoría y trazabilidad LLMOps."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    registro = {
        "logged_at_utc": datetime.now(timezone.utc).isoformat(),
        "timestamp_objetivo": timestamp_objetivo,
        "contexto_extra": contexto_extra,
        "fuente_decision": fuente_decision,
        "latencia_seg": round(latencia_seg, 3),
        "decision": decision,
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def build_tau_agent(predictions_path: Path):
    """Construye y compila el grafo LangGraph del agente autónomo de tau_mode."""
    load_dotenv()
    tools = build_agent_tools(predictions_path)

    llm_primary = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", max_retries=2)
    llm_backup = ChatGoogleGenerativeAI(model="gemini-3.5-flash", max_retries=2)

    llm_with_tools = llm_primary.bind_tools(tools).with_fallbacks([llm_backup.bind_tools(tools)])
    llm_structured = llm_primary.with_structured_output(DecisionTau).with_fallbacks(
        [llm_backup.with_structured_output(DecisionTau)]
    )

    def nodo_recolector(state: AgentState) -> dict[str, Any]:
        mensajes = [SystemMessage(content=SYSTEM_PROMPT_TAU)] + state["messages"]
        respuesta = llm_with_tools.invoke(mensajes)
        return {
            "messages": [respuesta],
            "iteraciones_tools": state.get("iteraciones_tools", 0) + 1,
        }

    def decidir_siguiente_paso(state: AgentState) -> str:
        ultimo = state["messages"][-1]
        if getattr(ultimo, "tool_calls", None) and state.get("iteraciones_tools", 0) < 4:
            return "herramientas"
        return "decision_estructurada"

    def nodo_decision(state: AgentState) -> dict[str, Any]:
        mensajes = [SystemMessage(content=SYSTEM_PROMPT_TAU)] + state["messages"] + [
            HumanMessage(content="Con los datos recopilados, emite ahora tu DecisionTau final.")
        ]
        try:
            resultado: DecisionTau = llm_structured.invoke(mensajes)
            return {
                "decision": resultado.model_dump(),
                "fuente_decision": "LLM_AGENT",
            }
        except Exception as exc:
            logger.error("Fallback determinista activado en nodo_decision: %s", exc)
            fb = calcular_fallback_determinista(type(exc).__name__)
            return {
                "decision": fb.model_dump(),
                "fuente_decision": "FALLBACK_DETERMINISTA",
            }

    grafo = StateGraph(AgentState)
    grafo.add_node("recolector", nodo_recolector)
    grafo.add_node("herramientas", ToolNode(tools))
    grafo.add_node("decision_estructurada", nodo_decision)

    grafo.set_entry_point("recolector")
    grafo.add_conditional_edges(
        "recolector",
        decidir_siguiente_paso,
        {"herramientas": "herramientas", "decision_estructurada": "decision_estructurada"},
    )
    grafo.add_edge("herramientas", "recolector")
    grafo.add_edge("decision_estructurada", END)

    return grafo.compile()


def decidir_tau(
    timestamp_iso: str,
    predictions_path: Path,
    contexto_extra: str = "Sin incidencias especiales reportadas en Zaragoza.",
    log_path: Optional[Path] = None,
    agent_app: Any = None,
) -> dict[str, Any]:
    """Punto de entrada principal para obtener tau_mode desde scripts/ o src/routing/."""
    t0 = time.time()
    prompt_usuario = (
        f"Calcula el parámetro tau_mode para el ciclo de rutas de 90 minutos "
        f"en el instante '{timestamp_iso}'. Contexto operativo adicional: {contexto_extra}"
    )

    try:
        app = agent_app or build_tau_agent(predictions_path=predictions_path)
        res = app.invoke(
            {
                "messages": [HumanMessage(content=prompt_usuario)],
                "timestamp_objetivo": timestamp_iso,
                "contexto_extra": contexto_extra,
                "decision": None,
                "fuente_decision": "",
                "iteraciones_tools": 0,
            }
        )
        decision = res["decision"]
        fuente = res["fuente_decision"]
    except Exception as exc:
        logger.error("Error crítico ejecutando el grafo del agente: %s", exc)
        decision = calcular_fallback_determinista(type(exc).__name__).model_dump()
        fuente = "FALLBACK_DETERMINISTA"

    latencia = time.time() - t0
    if log_path is not None:
        _log_decision_llmops(log_path, timestamp_iso, contexto_extra, decision, fuente, latencia)

    return {
        "decision": decision,
        "fuente_decision": fuente,
        "latencia_seg": round(latencia, 3),
    }