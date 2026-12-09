"""Panel operativo interactivo en Streamlit para SmartRebalance ZGZ."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from app.backend import (
    clear_routes_cache,
    configure_runtime_secrets,
    execute_dispatch_from_ui,
    get_output_dir,
    load_latest_plan_artifacts,
    verify_session_token,
)
from app.admin_portal import render_admin_portal
from app.login_view import render_login_view
from app.sidebar import render_operator_sidebar
from app.views.dispatch_view import render_dispatch_view
from app.views.shifts_view import render_shifts_view

st.set_page_config(
    page_title="SmartRebalance ZGZ · Panel Operativo",
    page_icon="🚲",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _apply_theme_and_layout_css(theme: str) -> None:
    """Oculta la barra superior de Streamlit dejando visible el botón de abrir barra lateral."""
    is_dark = theme == "dark"

    bg_main = "#0E1117" if is_dark else "#FFFFFF"
    bg_sidebar = "#1A1D24" if is_dark else "#F0F2F6"
    bg_input = "#262730" if is_dark else "#FFFFFF"
    text_color = "#FAFAFA" if is_dark else "#1F2937"
    muted_text = "#9CA3AF" if is_dark else "#4B5563"
    border_color = "#374151" if is_dark else "#D1D5DB"

    # Estilo minimalista neutro para los botones de tema
    theme_btn_active_bg = "#2D333F" if is_dark else "#FFFFFF"
    theme_btn_active_border = "#6B7280" if is_dark else "#9CA3AF"

    st.markdown(
        f"""
        <style>
            /* Evitar salto horizontal al aparecer/desaparecer el scroll vertical */
            html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
                scrollbar-gutter: stable;
            }}

            /* Barra superior transparente, manteniendo visible y clickable el botón de abrir sidebar */
            header[data-testid="stHeader"] {{
                background: transparent !important;
                pointer-events: none;
            }}
            [data-testid="stDecoration"],
            [data-testid="stStatusWidget"],
            [data-testid="stToolbarActions"],
            [data-testid="stMainMenu"],
            .stDeployButton {{
                display: none !important;
            }}
            [data-testid="stExpandSidebarButton"],
            header[data-testid="stHeader"] button {{
                pointer-events: auto !important;
                visibility: visible !important;
                color: {text_color} !important;
            }}

            /* Márgenes compactos en el área principal */
            .block-container {{
                padding-top: 1.5rem !important;
                padding-bottom: 1rem !important;
            }}
            div[data-testid="stMetric"] {{
            padding: 0.25rem 0;
            }}
            .kpi-card {{
                border: 1px solid rgba(156, 163, 175, 0.24);
                border-radius: 12px;
                padding: 0.75rem 0.65rem;
                text-align: center;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                min-height: 112px;
                background: rgba(156, 163, 175, 0.03);
            }}
            .kpi-card-label {{
                font-size: 0.85rem;
                opacity: 0.78;
                margin-bottom: 0.25rem;
                line-height: 1.2;
            }}
            .kpi-card-value {{
                font-size: 2.05rem;
                font-weight: 400;
                line-height: 1.15;
                white-space: nowrap;
            }}
            .kpi-card-pill-wrap {{
                margin-top: 0.42rem;
                display: flex;
                justify-content: center;
            }}
            .kpi-card-pill {{
                display: inline-flex;
                align-items: center;
                gap: 4px;
                font-size: 0.82rem;
                font-weight: 500;
                padding: 0.16rem 0.7rem;
                border-radius: 999px;
                white-space: nowrap;
            }}
            
            /* Separación entre la línea de las pestañas y las 4 tarjetas */
            div[data-testid="stTabs"] [role="tablist"] {{
                margin-bottom: -0.5rem !important;
            }}
            /* Separación entre las 4 tarjetas y el mapa */
            [data-testid="stIFrame"] {{
                margin-top: 1rem !important;
            }}

            /* Compactar cabecera de la barra lateral y subir botones de tema a la altura de << */
            [data-testid="stSidebarHeader"] {{
                padding: 0.45rem 0.75rem 0 0.75rem !important;
                height: 2.3rem !important;
                min-height: 2.3rem !important;
            }}
            [data-testid="stSidebarUserContent"] {{
                padding-top: 0 !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type {{
                margin-top: -2.2rem !important;
                margin-bottom: 0.15rem !important;
                max-width: 72% !important;
                margin-left: 1rem !important;
            }}
            [data-testid="stSidebarUserContent"] h1 {{
                margin-top: 0.15rem !important;
                padding-top: 0 !important;
            }}

            /* Diseño discreto monocromático e iconos más grandes para sol y luna */
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button {{
                min-height: 2.15rem !important;
                height: 2.15rem !important;
                width: 2.4rem !important; min-width: 2.4rem !important;
                padding: 0 !important;
                border-radius: 8px !important;
                box-shadow: none !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button p {{
                font-size: 1.35rem !important;
                line-height: 1 !important;
                margin: 0 !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="primary"] {{
                background-color: {theme_btn_active_bg} !important;
                border: 1.5px solid {theme_btn_active_border} !important;
                color: {text_color} !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="secondary"] {{
                background-color: transparent !important;
                border: 1px solid transparent !important;
                color: {muted_text} !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="secondary"]:hover {{
                border-color: {border_color} !important;
                color: {text_color} !important;
            }}

            /* Colores del tema activo (Claro / Oscuro) */
            .stApp,
            [data-testid="stAppViewContainer"] {{
                background-color: {bg_main} !important;
                color: {text_color} !important;
            }}
            [data-testid="stSidebar"],
            [data-testid="stSidebar"] > div:first-child {{
                background-color: {bg_sidebar} !important;
                color: {text_color} !important;
            }}
            .stApp h1, .stApp h2, .stApp h3, .stApp h4,
            .stApp p, .stApp label, .stApp span,
            [data-testid="stMetricValue"],
            [data-testid="stMetricLabel"] {{
                color: {text_color};
            }}
            .stApp small,
            [data-testid="stCaptionContainer"] p {{
                color: {muted_text} !important;
            }}

            /* Inputs, desplegables y áreas de texto */
            textarea, input, [data-baseweb="select"] > div {{
                background-color: {bg_input} !important;
                color: {text_color} !important;
                border-color: {border_color} !important;
            }}

            /* Botón principal de despacho en verde y pestañas */
            [data-testid="stSidebar"] > div button[kind="primary"] {{
                background-color: #1B7F3A !important;
                border-color: #1B7F3A !important;
                color: #FFFFFF !important;
            }}
            button[kind="secondary"] {{
                background-color: {bg_input} !important;
                color: {text_color} !important;
                border: 1px solid {border_color} !important;
            }}
            button[data-baseweb="tab"] p {{
                color: {text_color} !important;
            }}
            hr {{
                border-color: {border_color} !important;
            }}

            /* Ocultar barra flotante superior de tablas (descarga, lupa, ampliar) */
            [data-testid="stElementToolbar"] {{
                display: none !important;
            }}

            /* Ocultar icono de ancla/enlace en los encabezados */
            [data-testid="stHeaderActionElements"] {{
                display: none !important;
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )

def _init_session_state(output_dir: Path) -> None:
    """Inicializa o recarga el último plan persistido al cambiar de entorno o si no hay plan en memoria."""
    env_key = str(output_dir.resolve())
    if st.session_state.get("active_env_dir") != env_key or st.session_state.get("active_plan") is None:
        plan, map_html, plan_path, html_path = load_latest_plan_artifacts(output_dir)
        st.session_state["active_env_dir"] = env_key
        st.session_state["active_plan"] = plan
        st.session_state["active_map_html"] = map_html
        st.session_state["active_plan_path"] = plan_path
        st.session_state["active_html_path"] = html_path


def main() -> None:
    if "ui_theme" not in st.session_state:
        st.session_state["ui_theme"] = "light"

    _apply_theme_and_layout_css(st.session_state["ui_theme"])
    secrets_status = configure_runtime_secrets()

    # 1. Restaurar sesión desde URL si el usuario pulsó F5
    auth_role = st.session_state.get("auth_role")
    if auth_role not in ("operator", "admin"):
        token = st.query_params.get("session", "")
        restored_role, restored_user = verify_session_token(token)
        if restored_role and restored_user:
            st.session_state["auth_role"] = restored_role
            st.session_state["auth_user"] = restored_user
            auth_role = restored_role
        else:
            st.query_params.pop("session", None)
            render_login_view()
            return

    output_dir = get_output_dir("Producción (data/routes)")
    _init_session_state(output_dir)

    # 2. Portal de Administrador (módulo independiente)
    if auth_role == "admin":
        render_admin_portal(output_dir=output_dir, secrets_status=secrets_status)
        return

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
                status.update(
                    label=f"Despacho listo: {plan.kpis.total_bikes_moved} bicis en {plan.kpis.total_stops} paradas",
                    state="complete",
                    expanded=False,
                )
            except Exception as exc:
                status.update(label="Error durante el cálculo de rutas", state="error", expanded=True)
                st.exception(exc)

    # Cuerpo principal del operario: 2 pestañas limpias
    active_plan = st.session_state.get("active_plan")
    active_map_html = st.session_state.get("active_map_html")
    active_plan_path = st.session_state.get("active_plan_path")
    active_html_path = st.session_state.get("active_html_path")

    tab_map, tab_shifts = st.tabs(
    ["🗺️ Mapa y mi ruta", "📅 Turnos y cuadrante"]
    )

    with tab_map:
        render_dispatch_view(
            plan=active_plan,
            map_html=active_map_html,
            plan_path=active_plan_path,
            html_path=active_html_path,
            show_tau_details=False,
            show_downloads=False,
            focus_operator_name=st.session_state.get("auth_user"),
        )

    with tab_shifts:
        render_shifts_view(current_operator=st.session_state.get("auth_user"))


if __name__ == "__main__":
    main()