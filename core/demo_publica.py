"""Demo pública de SAVA Stock Licencia (`DEMO_PUBLICA = "si"` en los secrets).

Es la demostración que SAVA muestra a posibles clientes: un negocio
FICTICIO («Demo SAVA Licencia») con usuarios, catálogo y 30 días de ventas
inventados por `scripts/seed_demo.py`. Ningún dato real.

- La base vive en su propio repositorio privado (nunca en el de un cliente).
- Se regenera sola una vez al día (o si la base está vacía), para que
  «hoy» siempre tenga ventas y lo que cambie un visitante no dure.
- La regeneración publica a GitHub UNA sola vez al final (no una vez por
  día simulado).

Import perezoso de `scripts.seed_demo`: este módulo es importable y
testeable sin Streamlit.
"""
from __future__ import annotations

import threading
from datetime import date, timedelta

import pandas as pd

from core import schema
from core.config_inicial import completar_config_faltante
from core.timeutil import local_date, now_utc

__all__ = [
    "CLAVE_FECHA",
    "VERSION_DEMO",
    "marca_del_dia",
    "CLAVE_DEMO",
    "USUARIOS_DEMO",
    "activa",
    "hoy",
    "necesita_renovar",
    "renovar",
    "asegurar_demo_del_dia",
]

CLAVE_FECHA = "demo_publica_fecha"
# Subir este número obliga a rehacer la demo ya publicada aunque sea el mismo día
# (por ejemplo, cuando cambian el nombre del negocio o los datos de ejemplo).
VERSION_DEMO = "2"
# Usuarios y clave que crea `scripts/seed_demo.crear_usuarios_demo` (ficticios, solo para la demo).
CLAVE_DEMO = "Demo-12345"
USUARIOS_DEMO: tuple[tuple[str, str], ...] = (
    ("admin.demo", "Administrador (dueño): ve todo, inventario, análisis y ajustes"),
    ("vendedora.demo", "Vendedora: vende y ve solo sus ventas"),
)

_LOCK = threading.Lock()


def activa(valor: str | None) -> bool:
    return str(valor or "").strip().lower() in ("si", "sí", "true", "1")


def hoy() -> date:
    return local_date(now_utc())


def necesita_renovar(storage, dia: date) -> bool:
    """Base vacía o demo de otro día."""
    if storage.read_sheet(schema.USUARIOS).empty:
        return True
    return storage.get_config(CLAVE_FECHA, "") != marca_del_dia(dia)


def marca_del_dia(dia: date) -> str:
    """Lo que se guarda en la configuración: día de la demo y versión de sus datos."""
    return f"{dia.isoformat()}|v{VERSION_DEMO}"


def renovar(storage, dia: date, dias: int = 30, ventas_por_dia: int = 18) -> None:
    """Vacía TODA la base y la vuelve a llenar con la demo, terminando en `dia`."""
    from core import seguridad
    from scripts.seed_demo import poblar_demo

    sync = bool(getattr(storage, "sync_enabled", False))
    storage.sync_enabled = False  # un solo commit a GitHub al final, no uno por día simulado
    try:
        with storage.transaction() as tx:
            for hoja in schema.SHEET_NAMES:
                tx.write_sheet(hoja, pd.DataFrame(columns=schema.columnas(hoja)))
        poblar_demo(storage, dias=dias, ventas_por_dia=ventas_por_dia, seed=dia.toordinal(),
                    fecha_inicio=dia - timedelta(days=dias - 1))
    finally:
        storage.sync_enabled = sync
    with storage.transaction() as tx:
        completar_config_faltante(tx)
        seguridad.asegurar_maestro(tx)
        tx.set_config(CLAVE_FECHA, marca_del_dia(dia))


def asegurar_demo_del_dia(storage, dia: date | None = None) -> bool:
    """Regenera la demo si hace falta (una sola vez aunque haya varias sesiones). Devuelve si regeneró."""
    dia = dia or hoy()
    if not necesita_renovar(storage, dia):
        return False
    with _LOCK:
        if not necesita_renovar(storage, dia):
            return False
        renovar(storage, dia)
        return True
