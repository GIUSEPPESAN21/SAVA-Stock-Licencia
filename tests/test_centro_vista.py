"""La pestaña «Centro de inventario» se dibuja sin errores en sus cinco secciones."""
from __future__ import annotations

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

from views import centro_inventario  # noqa: E402


def _app(seccion: str) -> None:
    from types import SimpleNamespace

    import pandas as pd
    import streamlit as st

    from core import schema
    from tests.conftest import FakeStorage
    from views import ViewContext, centro_inventario

    if "s" not in st.session_state:
        s = FakeStorage()
        s._sheets[schema.PROVEEDORES] = pd.DataFrame(
            [{**{c: "" for c in schema.columnas(schema.PROVEEDORES)}, "id": "PR-1", "nombre": "Cueros <b>Valle</b>"}]
        )
        with s.transaction() as tx:
            tx.write_sheet(schema.PRODUCTOS, pd.DataFrame([
                {**{c: "" for c in schema.columnas(schema.PRODUCTOS)}, "id": f"P-{i}", "nombre": f"Bolso {i}",
                 "categoria": "Bolsos" if i % 2 else "Correas", "proveedor_id": "PR-1" if i < 3 else "",
                 "costo": 40_000, "precio": 90_000, "stock_minimo": 3, "activo": True,
                 "created_at": "2026-01-01T00:00:00Z"}
                for i in range(5)
            ]))
            tx.write_sheet(schema.STOCK, pd.DataFrame([
                {"producto_id": f"P-{i}", "sede_id": schema.SEDE_PRINCIPAL, "cantidad": i * 2,
                 "created_at": "", "updated_at": ""}
                for i in range(5)
            ]))
        st.session_state.s = s
    st.session_state.setdefault("centro_seccion", seccion)
    ctx = ViewContext(storage=st.session_state.s, usuario=SimpleNamespace(id="U-1", rol="admin"), rerun=st.rerun)
    centro_inventario.render(ctx, "admin")


@pytest.mark.parametrize("seccion", centro_inventario.SECCIONES)
def test_cada_seccion_se_dibuja_sin_errores(seccion):
    at = AppTest.from_function(_app, args=(seccion,), default_timeout=30)
    at.run()
    assert not at.exception
    assert not at.error


def test_precios_se_guardan_desde_la_pantalla():
    at = AppTest.from_function(_app, args=("Precios",), default_timeout=30)
    at.run()
    at.checkbox(key="centro_precios_ok").check().run()
    at.button(key="centro_precios_guardar").click().run()
    assert not at.exception
    assert at.session_state.s.read_sheet("productos")["precio"].astype(int).tolist() == [94_500] * 5


def test_pedido_muestra_texto_para_copiar_sin_html():
    at = AppTest.from_function(_app, args=("Pedido",), default_timeout=30)
    at.run()
    assert at.code and at.code[0].value.startswith("Hola Cueros <b>Valle</b>,")
