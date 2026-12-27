"""Escáner de códigos de barras con la cámara del celular (solo interfaz).

Mismo componente que SAVA Stock y SAVA Basic (`views/escaner_web/`): el celular decodifica el código con su
lector nativo o con @zxing/library 0.23.0 (Apache-2.0, copiado en el repositorio, nada se carga de internet).
La imagen nunca sale del celular: a Python solo llega el texto del código. Si la cámara no abre, queda el campo de
siempre (lector USB o escribir el código).
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_CARPETA = Path(__file__).resolve().parent / "escaner_web"
_componente = components.declare_component("escaner_sava", path=str(_CARPETA))

# Paleta de la marca de ejemplo de la Licencia (CLAUDE.md, regla 8), en las variables que usa el componente.
PALETA_CSS = (
    ":root{--sb-primario:#0F766E;--sb-oscuro:#12302C;--sb-tinta:#12302C;--sb-suave:#5EC9BB;"
    "--sb-linea:#CFE7E3;--sb-fondo:#FFFFFF;}"
)


def _nuevo(clave: str, lectura: str) -> bool:
    """True solo la primera vez que llega una lectura (el componente repite su valor en cada recarga)."""
    marca = f"_escaner_visto_{clave}"
    if not lectura or st.session_state.get(marca) == lectura:
        return False
    st.session_state[marca] = lectura
    return True


def escaner(clave: str, texto_boton: str = "") -> str:
    """Muestra el botón de la cámara y devuelve un código NUEVO una sola vez ("" si no hay lectura nueva)."""
    valor = _componente(paleta=PALETA_CSS, texto_boton=texto_boton, key=f"cam_{clave}", default=None)
    if isinstance(valor, dict):
        codigo, lectura = str(valor.get("codigo") or "")[:40], str(valor.get("lectura") or "")[:80]
        if codigo and _nuevo(clave, lectura):
            return codigo
    return ""


def con_camara(clave: str, etiqueta: str = "Escanear con la cámara del celular", texto_boton: str = "") -> str:
    """Interruptor + escáner: la cámara solo se arma si la persona la pide (así no pesa en el computador)."""
    if not st.toggle(etiqueta, key=f"{clave}_camara"):
        return ""
    return escaner(clave, texto_boton=texto_boton)
