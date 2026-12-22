"""Demo pública (DEMO_PUBLICA="si"): se arma sola, una vez al día, con datos ficticios."""
from __future__ import annotations

from datetime import date

from core import auth, demo_publica, schema
from core.storage import Storage


def _storage(tmp_path) -> Storage:
    return Storage(local_path=tmp_path / "demo.xlsx", github_repo=None, github_token=None, archive_repo=None,
                   sync_enabled=False)


def test_activa():
    assert demo_publica.activa("si") and demo_publica.activa(" Sí ") and demo_publica.activa("true")
    assert not demo_publica.activa(None) and not demo_publica.activa("") and not demo_publica.activa("no")


def test_se_arma_sola_y_se_renueva_cada_dia(tmp_path):
    s = _storage(tmp_path)
    dia = date(2026, 12, 9)
    assert demo_publica.necesita_renovar(s, dia)
    assert demo_publica.asegurar_demo_del_dia(s, dia)
    assert not demo_publica.asegurar_demo_del_dia(s, dia)  # mismo día: no se vuelve a armar
    usuarios = s.read_sheet(schema.USUARIOS)
    assert set(usuarios["usuario"]) == {u for u, _ in demo_publica.USUARIOS_DEMO}
    assert auth.login(s, "vendedora.demo", demo_publica.clave()).ok
    ventas = s.read_sheet(schema.VENTAS)
    assert len(ventas) > 100
    assert ventas["fecha_hora_utc"].astype(str).str[:10].max() >= "2026-12-09"
    assert s.get_config("negocio_nombre").startswith("Demo SAVA Licencia")

    assert demo_publica.necesita_renovar(s, date(2026, 12, 10))
    assert demo_publica.asegurar_demo_del_dia(s, date(2026, 12, 10))
    assert len(s.read_sheet(schema.USUARIOS)) == 2  # se vació antes de volver a llenar
    assert s.get_config(demo_publica.CLAVE_FECHA) == "2026-12-10|v" + demo_publica.VERSION_DEMO


def test_demo_de_version_anterior_se_rehace_el_mismo_dia(tmp_path):
    s = _storage(tmp_path)
    dia = date(2026, 12, 9)
    demo_publica.asegurar_demo_del_dia(s, dia)
    with s.transaction() as tx:
        tx.set_config(demo_publica.CLAVE_FECHA, dia.isoformat())  # marca vieja, sin versión
    assert demo_publica.necesita_renovar(s, dia)
    assert demo_publica.asegurar_demo_del_dia(s, dia)
    assert not demo_publica.necesita_renovar(s, dia)


def test_la_demo_repone_mercancia_y_no_queda_casi_todo_agotado(storage):
    from core import centro, inventory

    dia = date(2026, 12, 12)
    demo_publica.renovar(storage, dia)
    movs = storage.read_sheet(schema.MOVIMIENTOS)
    assert (movs["tipo"] == "entrada").any()
    assert inventory.verificar_integridad(storage, "admin") == []
    r = centro.resumen_salud(centro.salud_inventario(storage, "admin", dia))
    assert r.agotados < r.productos // 2


def test_la_clave_sale_de_los_secretos_y_al_cambiarla_se_rehace_la_demo(tmp_path, monkeypatch):
    s = _storage(tmp_path)
    dia = date(2026, 12, 9)
    demo_publica.asegurar_demo_del_dia(s, dia)
    anterior = demo_publica.clave()
    monkeypatch.setenv("DEMO_CLAVE", "Otra-clave-de-prueba-9")
    assert demo_publica.asegurar_demo_del_dia(s, dia)  # mismo día, pero la clave cambió
    assert not demo_publica.asegurar_demo_del_dia(s, dia)
    assert auth.login(s, "admin.demo", "Otra-clave-de-prueba-9").ok
    assert not auth.login(s, "admin.demo", anterior).ok


def test_la_portada_no_muestra_usuarios_ni_clave():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_string("from views import login\nlogin._aviso_demo_publica()").run()
    assert not at.exception
    texto = " ".join(i.value for i in at.info)
    assert "ficticios" in texto
    assert demo_publica.clave() not in texto and not any(u in texto for u, _ in demo_publica.USUARIOS_DEMO)
