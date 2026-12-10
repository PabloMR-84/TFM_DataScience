"""Portal del Administrador para SmartRebalance ZGZ."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

from app.backend import (
    clear_routes_cache,
    execute_dispatch_from_ui,
    find_matching_agent_decision,
    load_agent_decisions,
    load_fleet_history,
    load_model_metadata,
    load_training_history,
)
from app.sidebar import render_operator_sidebar, render_persistent_tabs
from app.views.audit_view import render_audit_view
from app.views.dispatch_view import render_dispatch_view
from app.views.fleet_view import render_fleet_view
from app.views.shifts_view import render_shifts_view

def render_admin_portal(
    output_dir: Path,
    secrets_status: dict[str, bool],
) -> None:
    """Renderiza el panel de administrador (base modular ampliable)."""
    if msg := st.session_state.pop("dispatch_success_toast", None):
        st.toast(msg, icon="✅")

    controls = render_operator_sidebar(
        output_dir=output_dir,
        secrets_status=secrets_status,
    )

    if controls.get("clear_cache_clicked"):
        removed_count = clear_routes_cache(output_dir)
        for key in ("active_plan", "active_map_html", "active_plan_path", "active_html_path"):
            st.session_state[key] = None
        st.toast(
            f"Caché borrada ({removed_count} archivos). El próximo despacho saldrá desde base (Cogullada).",
            icon="🗑️",
        )
        st.rerun()

    if controls["run_clicked"]:
        with st.status("Calculando rutas óptimas para la flota…", expanded=True) as status:
            try:
                plan, map_html, plan_path, html_path = execute_dispatch_from_ui(
                    output_dir=output_dir,
                    clean_output=controls["clean_output"],
                    reset_depot=controls["reset_depot"],
                    return_to_base=controls["return_to_base"],
                    skip_etl=controls["skip_etl"],
                    skip_predict=controls["skip_predict"],
                    timestamp_iso=controls["timestamp_iso"],
                    tau_mode_override=controls["tau_mode_override"],
                    horizonte_override=controls["horizonte_override"],
                    contexto_extra=controls["contexto_extra"],
                    use_shift_schedule=controls["use_shift_schedule"],
                    enable_cascade=controls["enable_cascade"],
                )
                st.session_state["active_plan"] = plan
                st.session_state["active_map_html"] = map_html
                st.session_state["active_plan_path"] = plan_path
                st.session_state["active_html_path"] = html_path
                st.session_state["reset_contexto_extra"] = True
                st.session_state["dispatch_success_toast"] = (
                    f"Despacho listo: {plan.kpis.total_bikes_moved} bicis "
                    f"en {plan.kpis.total_stops} paradas."
                )
                st.rerun()
            except Exception as exc:
                status.update(label="Error durante el cálculo de rutas", state="error", expanded=True)
                st.exception(exc)



    active_plan = st.session_state.get("active_plan")
    active_map_html = st.session_state.get("active_map_html")
    active_plan_path = st.session_state.get("active_plan_path")
    active_html_path = st.session_state.get("active_html_path")

    active_tab = render_persistent_tabs(
        {
            "map": "🗺️ Mapa de rutas",
            "fleet": "🚐 Flota y hojas de ruta",
            "shifts": "📅 Turnos y plantilla",
            "audit": "📊 Auditoría y MLOps",
        },
        key="admin_active_tab",
    )

    if active_tab == "map":
        agent_record = (
            find_matching_agent_decision(active_plan)
            if active_plan is not None
            else None
        )
        render_dispatch_view(
            plan=active_plan,
            map_html=active_map_html,
            plan_path=active_plan_path,
            html_path=active_html_path,
            agent_record=agent_record,
            show_tau_details=True,
            show_downloads=True,
            focus_operator_name=None,
        )
    elif active_tab == "fleet":
        render_fleet_view(plan=active_plan)
    elif active_tab == "shifts":
        render_shifts_view(current_operator=None, is_admin=True)
    elif active_tab == "audit":
        render_audit_view(
            fleet_history=load_fleet_history(output_dir),
            agent_decisions=load_agent_decisions(),
            model_meta=load_model_metadata(),
            training_history=load_training_history(),
        )