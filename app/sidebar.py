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
            # with st.popover(
            #     "☾",
            #     help="Tema oscuro",
            #     use_container_width=True,
            # ):
            #     st.markdown("🌙 **Modo oscuro no disponible todavía.**  \n¡Próximamente!")

        st.title("🚲 SmartRebalance ZGZ")
        st.caption("Panel operativo · Bizi Zaragoza")

        # Estado actual de la flota
        fleet_state = load_current_fleet_state(output_dir)
        if fleet_state:
            st.success(f"Flota en servicio ({len(fleet_state)} furgonetas enlazadas).")
        else:
            st.info("Inicio de jornada: salida desde **Base Cogullada**.")

        is_admin = st.session_state.get("auth_role") == "admin"
        default_contexto = "Sin incidencias especiales reportadas en Zaragoza."
        contexto_extra = default_contexto
        run_clicked = False
        clear_cache_clicked = False

        if is_admin:
            st.divider()

            # Reporte rápido de incidencias urbanas para el agente
            if (
                st.session_state.pop("reset_contexto_extra", False)
                or "sidebar_contexto_extra" not in st.session_state
            ):
                st.session_state["sidebar_contexto_extra"] = default_contexto

            contexto_extra = st.text_area(
                "Incidencias o avisos en Zaragoza",
                key="sidebar_contexto_extra",
                height=85,
                help=(
                    "**Prototipo (contexto para el Agente τ):**\n\n"
                    "- **Cuándo influye:** únicamente en la **siguiente generación de rutas** "
                    "(no recalcula al instante), ayudando al agente LLM a ajustar `τ_mode` y el horizonte.\n"
                    "- **En qué NO influye:** no corta calles, no bloquea estaciones en OR-Tools "
                    "y se ignora si usas `τ_mode` en modo manual.\n\n"
                    "*Ej.: Partido en La Romareda, huelga de tranvía, lluvia fuerte…*"
                ),
            )

            if not secrets_status.get("gemini", False):
                st.caption("⚠️ Modo respaldo automático activo (sin clave Gemini).")

            run_clicked = st.button(
                "🔄 Generar nuevo despliegue",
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

        # Fijar el bloque de cierre de sesión al borde inferior sin scroll innecesario
        st.markdown(
            """
            <style>
            [data-testid="stSidebar"] > div:first-child,
            [data-testid="stSidebarContent"] {
                display: flex !important;
                flex-direction: column !important;
                height: 100% !important;
            }
            [data-testid="stSidebarHeader"] {
                flex: 0 0 auto !important;
            }
            [data-testid="stSidebarUserContent"] {
                display: flex !important;
                flex-direction: column !important;
                flex: 1 1 auto !important;
                padding-bottom: 1.75rem !important;
                box-sizing: border-box !important;
            }
            [data-testid="stSidebarUserContent"] > div,
            [data-testid="stSidebarUserContent"] > div > div:has(> [data-testid="stVerticalBlock"]),
            [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]:has(> div .sidebar-footer-anchor) {
                display: flex !important;
                flex-direction: column !important;
                flex: 1 1 auto !important;
            }
            [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] > div:has(.sidebar-footer-anchor) {
                margin-top: auto !important;
                padding-top: 0.75rem !important;
            }
            </style>
            <span class="sidebar-footer-anchor"></span>
            <hr style="margin: 0 0 0.25rem 0; border: none; border-top: 1px solid rgba(156, 163, 175, 0.35);" />
            """,
            unsafe_allow_html=True,
        )

        auth_user = st.session_state.get("auth_user", "")
        if auth_user:
            st.caption(f"Sesión activa: **{auth_user}**")
        if st.button("🚪 Cerrar sesión", use_container_width=True, key="btn_logout"):
            st.session_state.pop("auth_role", None)
            st.session_state.pop("auth_user", None)
            st.query_params.pop("session", None)
            st.query_params.pop("tab", None)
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

def render_persistent_tabs(
    tabs: dict[str, str],
    key: str = "main_nav_tab",
    query_param: str = "tab",
) -> str:
    """Barra de pestañas persistente ante recargas (F5) mediante st.query_params."""
    valid_keys = list(tabs.keys())
    default_key = valid_keys[0]

    # 1. Inicializar desde la URL si el valor es válido para el rol actual
    url_val = st.query_params.get(query_param)
    if key not in st.session_state:
        st.session_state[key] = url_val if url_val in valid_keys else default_key
    elif st.session_state[key] not in valid_keys:
        st.session_state[key] = default_key

    # 2. Renderizar barra de pestañas
    selected = st.segmented_control(
        "Navegación principal",
        options=valid_keys,
        format_func=lambda k: tabs[k],
        default=st.session_state[key],
        label_visibility="collapsed",
        key=f"{key}_seg",
    )
    if selected in valid_keys:
        st.session_state[key] = selected

    active = st.session_state[key]
    if st.query_params.get(query_param) != active:
        st.query_params[query_param] = active

    st.markdown(
        '<hr style="margin: 0.35rem 0 0.85rem 0; border: none; '
        'border-top: 1px solid rgba(156,163,175,0.3);" />',
        unsafe_allow_html=True,
    )
    return active