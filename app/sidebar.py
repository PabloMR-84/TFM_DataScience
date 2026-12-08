"""Barra lateral de la aplicación (vista operario y futuro acceso administrador)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

from app.backend import load_current_fleet_state


def render_operator_sidebar(
    output_dir: Path,
    secrets_status: dict[str, bool],
) -> dict[str, Any]:
    """Renderiza la barra lateral simplificada para el operario de distribución."""
    with st.sidebar:
        # Botones monocromáticos de tema alineados a la altura de la flecha <<
        current_theme = st.session_state.get("ui_theme", "light")
        col_light, col_dark, _ = st.columns([1, 1, 3.4], gap="small")
        with col_light:

            if st.button(
                "☀",
                key="btn_theme_light",
                help="Tema claro",
                type="primary" if current_theme == "light" else "secondary",
                use_container_width=True,
            ):
                st.session_state["ui_theme"] = "light"
                st.rerun()
        with col_dark:
            if st.button(
                "☾",
                key="btn_theme_dark",
                help="Tema oscuro",
                type="primary" if current_theme == "dark" else "secondary",
                use_container_width=True,
            ):
                st.session_state["ui_theme"] = "dark"
                st.rerun()

        st.title("🚲 SmartRebalance ZGZ")
        st.caption("Panel operativo · Bizi Zaragoza")

        # Estado actual de la flota
        fleet_state = load_current_fleet_state(output_dir)
        if fleet_state:
            st.success(f"Flota en servicio ({len(fleet_state)} furgonetas enlazadas).")
        else:
            st.info("Inicio de jornada: salida desde **Base Cogullada**.")

        st.divider()

        # Reporte rápido de incidencias urbanas para el agente
        contexto_extra = st.text_area(
            "Incidencias o avisos en Zaragoza",
            value="Sin incidencias especiales reportadas en Zaragoza.",
            height=90,
            help="Ej.: Cortes de tráfico, lluvia fuerte, partido en La Romareda...",
        )

        if not secrets_status.get("gemini", False):
            st.caption("⚠️ Modo respaldo automático activo (sin clave Gemini).")

        run_clicked = st.button(
            "🔄 Generar nuevo despacho",
            type="primary",
            use_container_width=True,
            key="btn_run_dispatch",
        )

        clear_cache_clicked = st.button(
            "🗑️ Borrar caché de rutas",
            use_container_width=True,
            help="Elimina las rutas guardadas y fleet_state.json para que el próximo cálculo salga desde Cogullada.",
            key="btn_clear_routes_cache",
        )   

        # Espacio reservado al fondo para el futuro acceso administrador
        st.divider()
        auth_user = st.session_state.get("auth_user", "")
        if auth_user:
            st.caption(f"Sesión activa: **{auth_user}**")
        if st.button("🚪 Cerrar sesión", use_container_width=True, key="btn_logout"):
            st.session_state.pop("auth_role", None)
            st.session_state.pop("auth_user", None)
            st.query_params.pop("session", None)
            st.rerun()
        

    return {
        "run_clicked": run_clicked,
        "clear_cache_clicked": clear_cache_clicked,
        "contexto_extra": contexto_extra,
        "clean_output": False,
        "reset_depot": False,
        "return_to_base": False,
        "skip_etl": False,
        "skip_predict": False,
        "timestamp_iso": None,
        "tau_mode_override": None,
        "horizonte_override": "+1h/+2h",
        "use_shift_schedule": True,
        "enable_cascade": True,
    }