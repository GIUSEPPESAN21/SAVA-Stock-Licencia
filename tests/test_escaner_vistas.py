"""Cámara del celular en Vender e Inventario: lo leído entra a la cuenta o deja elegido el producto.

El componente de la cámara no corre sin navegador, así que aquí se reemplaza por uno falso que «lee» el código
guardado en `_codigo_falso` una sola vez (como el de verdad, que entrega cada lectura una vez).
"""
from __future__ import annotations

from streamlit.testing.v1 import AppTest


def _script(db_path: str, vista: str) -> None:  # corre DENTRO de AppTest
    import importlib

    import streamlit as st

    import views.escaner as escaner_mod
    from core import auth, inventory
    from core.storage import Storage
    from views import ViewContext

    escaner_mod.escaner = lambda clave, texto_boton="": st.session_state.pop("_codigo_falso", "")
    if "_storage" not in st.session_state:
        storage = Storage(local_path=db_path, sync_enabled=False)
        with storage.transaction() as tx:
            inventory.crear_producto(
                tx, "admin", nombre="Bolso Camara", usuario_id="U-000001", categoria="Bolsos",
                costo=40000, precio=85000, codigo_barras="7700000000999", stock_inicial=10,
            )
        st.session_state["_storage"] = storage
    usuario = auth.Usuario(
        id="U-000001", nombre="Admin", usuario="admin", rol="admin", activo=True,
        must_change_password=False, session_epoch=1,
    )
    modulo = importlib.import_module(f"views.{vista}")
    modulo.render(ViewContext(storage=st.session_state["_storage"], usuario=usuario, rerun=st.rerun))


def _app(tmp_path, vista: str) -> AppTest:
    at = AppTest.from_function(_script, args=(str(tmp_path / "SAVA_LICENCIA_DB.xlsx"), vista), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def test_vender_escanear_con_la_camara_agrega_a_la_cuenta(tmp_path):
    at = _app(tmp_path, "vender")
    at.toggle(key="vender_camara").set_value(True).run()
    assert not at.exception, at.exception
    at.session_state["_codigo_falso"] = "7700000000999"
    at.run()
    assert not at.exception, at.exception
    assert [(l["nombre_snapshot"], l["cantidad"]) for l in at.session_state["vender_carrito"]] == [("Bolso Camara", 1)]
    at.session_state["_codigo_falso"] = "7700000000999"  # el mismo producto otra vez suma
    at.run()
    assert at.session_state["vender_carrito"][0]["cantidad"] == 2
    assert at.number_input(key="vender_cant_0").value == 2


def test_vender_codigo_desconocido_avisa_y_no_agrega(tmp_path):
    at = _app(tmp_path, "vender")
    at.toggle(key="vender_camara").set_value(True).run()
    at.session_state["_codigo_falso"] = "7709999999999"
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["vender_carrito"] == []
    assert any("no está en ningún producto" in w.value for w in at.warning)


def test_inventario_entrada_escanear_elige_el_producto(tmp_path):
    at = _app(tmp_path, "inventario")
    at.session_state["inventario_pestana"] = next(t.label for t in at.tabs if "Entrada" in t.label)
    at.run()
    assert not at.exception, at.exception
    at.toggle(key="inv_entrada_producto_camara").set_value(True).run()
    at.session_state["_codigo_falso"] = "7700000000999"
    at.run()
    assert not at.exception, at.exception
    assert "Bolso Camara" in at.selectbox(key="inv_entrada_producto").value
