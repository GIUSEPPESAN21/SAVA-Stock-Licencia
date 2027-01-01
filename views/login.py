"""Vista: Login. Propiedad de A5 (SHELL/TEMA/AJUSTES). Contrato: `render(ctx)`.

Formulario usuario/clave. Mensaje de error SIEMPRE genérico (lo decide
`core.auth.login`, aquí solo se muestra tal cual — nunca se revela si el
usuario existe o no, §10). Al autenticar con éxito, guarda la sesión en
`st.session_state` y pide un rerun; `app.py` se encarga de decidir la
siguiente pantalla (cambio de clave forzado o menú principal).
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

import streamlit as st

from core import auth, demo_publica, maestra, seguridad
from core.config import safe_secret
from core.timeutil import now_utc, to_iso_utc
from core.ui import mensaje_error_amable
from views import ViewContext, portada

# Portada igual en todos los programas de SAVA (identidad SAVA); por dentro, la marca del negocio.
_LOGO_SAVA_BLANCO = Path(__file__).resolve().parent.parent / "assets" / "brand" / "sava-logo-blanco.png"


_logger = logging.getLogger("licencia.seguridad")
_esperar = time.sleep  # punto de sustitución para las pruebas


def _registrar_ingreso(ctx: ViewContext, usuario_id: str, soporte: bool = False) -> None:
    """Deja constancia del ingreso en `auditoria`. Si falla (sin red), el
    ingreso NO se bloquea: queda en el log del servidor."""
    try:
        with ctx.storage.transaction() as tx:
            seguridad.registrar_evento(tx, usuario_id, "ingreso",
                                       "ingreso de soporte SAVA" if soporte else "inicio de sesión")
    except Exception:
        _logger.exception("no se pudo registrar el ingreso de %s en auditoría", usuario_id)


def _aviso_demo_publica() -> None:
    """Demo de SAVA: avisa que los datos son ficticios. Ni los usuarios ni la clave salen en la portada."""
    st.info(
        "**Demostración de SAVA Stock Licencia.** Negocio y datos ficticios; se renuevan cada día. "
        "El acceso se lo da su asesor de SAVA.",
        icon=":material/science:",
    )


def render(ctx: ViewContext) -> None:
    try:
        negocio = (ctx.storage.get_config("negocio_nombre", "") or "Mi negocio").split(" · ")[0]
    except Exception:  # sin base todavía: la portada no depende de ella
        negocio = "Mi negocio"
    with portada.portada(_LOGO_SAVA_BLANCO, negocio):
        if demo_publica.activa(safe_secret("DEMO_PUBLICA")):
            _aviso_demo_publica()
        else:
            st.caption("Ingrese con su usuario y contraseña.")
        with st.form("formulario_login", clear_on_submit=False):
            usuario = st.text_input("Usuario", icon=":material/person:")
            password = st.text_input("Contraseña", type="password", icon=":material/lock:")
            entrar = st.form_submit_button("Entrar", use_container_width=True, type="primary")
        mensaje_login = st.empty()

    if entrar:
        # Freno a la fuerza bruta en ESTA sesión del navegador (además del
        # bloqueo de 15 min por usuario de core.auth): 0, 0, 1, 2, 4, 8 s…
        pausa = seguridad.pausa_tras_fallos(st.session_state.get("_ot_login_fallos", 0))
        if pausa:
            _esperar(pausa)
        if not usuario or not password:
            mensaje_login.error("Usuario o contraseña incorrectos.")
        else:
            try:
                resultado = auth.login(ctx.storage, usuario, password, safe_secret("MASTER_PASSWORD"))
            except Exception as exc:  # nunca mostrar una traza de Python (§6)
                mensaje, _codigo = mensaje_error_amable(exc, contexto="login")
                mensaje_login.error(mensaje)
            else:
                if resultado.ok:
                    u = resultado.usuario
                    st.session_state.pop("_ot_login_fallos", None)
                    _registrar_ingreso(ctx, u.id, resultado.soporte)
                    ahora = to_iso_utc(now_utc())
                    st.session_state["sesion"] = {
                        "usuario_id": u.id,
                        "nombre": u.nombre,
                        "usuario": u.usuario,
                        "rol": u.rol,
                        "session_epoch": u.session_epoch,
                        "must_change_password": u.must_change_password and not resultado.soporte,
                        "soporte": maestra.marca(safe_secret("MASTER_PASSWORD")) if resultado.soporte else "",
                        "ultima_actividad_utc": ahora,
                        "inicio_utc": ahora,
                    }
                    ctx.rerun()
                else:
                    st.session_state["_ot_login_fallos"] = st.session_state.get("_ot_login_fallos", 0) + 1
                    _logger.warning("login fallido usuario=%r fallos_sesion=%s", usuario.strip()[:60],
                                    st.session_state["_ot_login_fallos"])
                    mensaje_login.error(resultado.motivo)
