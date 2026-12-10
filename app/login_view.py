"""Pantalla inicial de acceso (Operario / Administrador / Modo Demo) para SmartRebalance ZGZ."""
from __future__ import annotations

import streamlit as st

from app.backend import (
    create_session_token,
    is_demo_mode_enabled,
    load_all_operator_names,
    verify_admin_password,
    verify_operator_pin,
)


def render_login_view() -> None:
    """Renderiza el selector de acceso centrado antes de cargar el panel."""
    current_theme = st.session_state.get("ui_theme", "light")
    with st.container(key="login_theme_bar"):
        col_l, col_d, _ = st.columns([0.45, 0.45, 11.1], gap="small")
        with col_l:
            if st.button(
                "☀",
                key="login_btn_theme_light",
                help="Tema claro",
                type="primary" if current_theme == "light" else "secondary",
            ):
                st.session_state["ui_theme"] = "light"
                st.rerun()
        with col_d:
            if st.button(
                "☾",
                key="login_btn_theme_dark",
                help="Tema oscuro",
                type="primary" if current_theme == "dark" else "secondary",
            ):
                st.session_state["ui_theme"] = "dark"
                st.rerun()

    _, col_center, _ = st.columns([1.2, 1.6, 1.2])

    with col_center:
        st.markdown(
            """
            <div style="text-align: center; margin-top: -1rem; margin-bottom: 1.5rem;">
                <h1 style="margin-bottom: 0.25rem;">🚲 SmartRebalance ZGZ</h1>
                <p style="opacity: 0.75; margin: 0;">Panel operativo · Bizi Zaragoza</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        demo_enabled = is_demo_mode_enabled()
        tab_labels = ["🚐 Acceso operario", "🔐 Acceso administrador"]
        if demo_enabled:
            tab_labels.append("🎬 Modo Demo")

        tabs = st.tabs(tab_labels)
        tab_op, tab_admin = tabs[0], tabs[1]

        with tab_op:
            operators = load_all_operator_names()
            if not operators:
                with st.container(border=True):
                    st.warning("No se encontró la plantilla en `data/fleet/fleet_operators.json`.")
            else:
                with st.form("form_login_op", border=True):
                    selected_op = st.selectbox(
                        "Operario",
                        options=operators,
                        index=None,
                        placeholder="Selecciona tu nombre…",
                        key="login_op_select",
                    )
                    op_pin = st.text_input(
                        "Clave de acceso",
                        type="password",
                        placeholder="Introduce tu clave personal…",
                        key="login_op_pin",
                    )
                    submitted_op = st.form_submit_button(
                        "Entrar como operario",
                        type="primary",
                        use_container_width=True,
                    )
                    if submitted_op:
                        if not selected_op:
                            st.warning("Por favor, selecciona tu nombre de operario.")
                        elif verify_operator_pin(selected_op, op_pin):
                            st.session_state["auth_role"] = "operator"
                            st.session_state["auth_user"] = selected_op
                            st.query_params["session"] = create_session_token("operator", selected_op)
                            st.rerun()
                        else:
                            st.error("Clave incorrecta para este operario.")

        with tab_admin:
            with st.form("form_login_admin", border=True):
                admin_pwd = st.text_input(
                    "Clave de acceso",
                    type="password",
                    placeholder="Clave de administrador…",
                    key="login_admin_pwd",
                )
                submitted_admin = st.form_submit_button(
                    "Entrar como administrador",
                    type="primary",
                    use_container_width=True,
                )
                if submitted_admin:
                    if verify_admin_password(admin_pwd):
                        st.session_state["auth_role"] = "admin"
                        st.session_state["auth_user"] = "Administrador"
                        st.query_params["session"] = create_session_token("admin", "Administrador")
                        st.rerun()
                    else:
                        st.error("Clave de administrador incorrecta.")

        if demo_enabled:
            with tabs[2]:
                with st.container(border=True):
                    st.markdown("**Entorno interactivo sin credenciales ni consumo de API**")
                    st.markdown(
                        """
                        <p lang="es" style="
                            text-align: justify;
                            hyphens: auto;
                            -webkit-hyphens: auto;
                            overflow-wrap: break-word;
                            font-size: 0.875rem;
                            opacity: 0.72;
                            line-height: 1.5;
                            margin-bottom: 1rem;
                        ">
                            Explora tanto la vista de <strong>Administrador</strong> como la de <strong>Operario</strong>
                            sobre 12 simulaciones precalculadas (jueves laborable y martes festivo),
                            incluyendo cambios de turno, encadenamiento de rutas e incidencias urbanas.
                        </p>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        "🚀 Entrar al Modo Demo",
                        type="primary",
                        use_container_width=True,
                        key="btn_enter_demo_mode",
                    ):
                        st.session_state["auth_role"] = "demo"
                        st.session_state["auth_user"] = "Modo Demo"
                        st.query_params["session"] = create_session_token("demo", "Modo Demo")
                        st.rerun()