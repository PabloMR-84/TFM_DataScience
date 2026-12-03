"""Vista 1: Resumen de despacho, decisión del agente LLM y mapa interactivo."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import streamlit as st
import streamlit.components.v1 as components

from routing.schemas import RoutePlan

REGIMEN_BADGE = {
    "REACTIVO": ("🔴", "Prioriza corrección inmediata del estado real"),
    "HIBRIDO": ("🟠", "Equilibrio entre estado real y previsión LightGBM"),
    "PREDICTIVO": ("🟢", "Anticipación proactiva de demanda futura"),
}


def render_dispatch_view(
    plan: Optional[RoutePlan],
    map_html: Optional[str],
    plan_path: Optional[Path],
    html_path: Optional[Path],
    agent_record: Optional[dict[str, Any]],
) -> None:
    """Renderiza KPIs del plan activo, justificación de tau_mode y mapa Folium."""
    if plan is None:
        st.info(
            "No hay ningún plan cargado en el directorio seleccionado. "
            "Configura los parámetros en la barra lateral y pulsa **Ejecutar ciclo de despacho**."
        )
        return

    k = plan.kpis
    eff = (k.total_bikes_moved / k.total_distance_km) if k.total_distance_km > 0 else 0.0
    icono_reg, desc_reg = REGIMEN_BADGE.get(plan.regimen, ("⚪", ""))

    # Cabecera del plan
    st.subheader(f"Plan activo · `{plan.plan_id}`")
    st.caption(
        f"Corte objetivo: **{plan.timestamp_objetivo}** · "
        f"Origen: **{plan.start_mode.upper()}** · "
        f"Regreso a base: **{'Sí' if plan.return_to_base else 'No'}** · "
        f"Solver: `{plan.solver_status}` ({plan.solver_runtime_sec:.2f} s)"
    )

    # Fila de KPIs principales
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Bicis movidas", f"{k.total_bikes_moved}", f"↑{k.total_pickups} / ↓{k.total_dropoffs}")
    c2.metric("Paradas atendidas", f"{k.total_stops}", f"de {k.stations_candidates} candidatas")
    c3.metric("Distancia total", f"{k.total_distance_km:.1f} km", f"Ruta {k.total_route_distance_km:.1f} km")
    c4.metric("Eficiencia", f"{eff:.2f} bicis/km", f"Aprox. media {k.avg_approach_time_min:.1f} min")
    c5.metric("Duración máx. ruta", f"{k.max_route_duration_min:.1f} min", "Límite ≤ 90 min")

    st.divider()

    # Bloque de regulación de tau_mode (Agente LLM vs. Override manual)
    with st.container(border=True):
        col_tau, col_exp = st.columns([1.1, 2.4])

        with col_tau:
            st.markdown(f"#### {icono_reg} Regulación $\\tau_{{\\text{{mode}}}}$")
            st.metric(
                label=f"Régimen {plan.regimen}",
                value=f"τ = {plan.tau_mode:.2f}",
                delta=f"Horizonte {plan.horizonte_prioritario}",
                delta_color="off",
            )
            st.caption(desc_reg)

        with col_exp:
            if agent_record is not None:
                dec = agent_record.get("decision", {})
                fuente = agent_record.get("fuente_decision", "LLM_AGENT")
                latencia = agent_record.get("latencia_seg")
                factores = dec.get("factores_clave", [])
                justificacion = dec.get("justificacion", "")

                st.markdown(
                    f"**Fuente:** `{fuente}`"
                    + (f" · **Latencia:** `{latencia:.2f} s`" if latencia is not None else "")
                )
                if justificacion:
                    st.write(justificacion)
                if factores:
                    st.markdown("**Factores clave:** " + " · ".join(f"`{f}`" for f in factores))
            else:
                st.markdown("**Fuente:** `CONTROL MANUAL (OVERRIDE)` o sin registro coincidente en `logs/agent_decisions.jsonl`")
                st.write(
                    f"Plan resuelto con $\\tau_{{\\text{{mode}}}} = {plan.tau_mode:.2f}$ "
                    f"en régimen **{plan.regimen}** (horizonte **{plan.horizonte_prioritario}**)."
                )

    # Mapa interactivo Folium (Esri World Light Gray + Callejero IGN España)
    st.markdown("### Mapa operativo de rutas (Zaragoza)")
    if map_html:
        components.html(map_html, height=620, scrolling=False)
    else:
        st.warning("No se encontró el archivo HTML del mapa para este plan.")

    # Descargas rápidas
    dl1, dl2, _ = st.columns([1, 1, 2])
    if plan_path and plan_path.exists():
        dl1.download_button(
            label="Descargar plan (.json)",
            data=plan_path.read_text(encoding="utf-8"),
            file_name=plan_path.name,
            mime="application/json",
            use_container_width=True,
        )
    if html_path and html_path.exists():
        dl2.download_button(
            label="Descargar mapa (.html)",
            data=html_path.read_text(encoding="utf-8"),
            file_name=html_path.name,
            mime="text/html",
            use_container_width=True,
        )