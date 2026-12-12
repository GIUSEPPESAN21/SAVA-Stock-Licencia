"""Pruebas del Centro de inventario (core/centro.py)."""
from __future__ import annotations

import io
import uuid
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from core import centro, schema
from core.permissions import ADMIN, VENDEDOR, PermisoDenegadoError
from core.sales import confirmar_venta
from core.timeutil import BOGOTA, UTC, now_utc, to_iso_utc

HOY = date(2026, 12, 12)


def _iso_local(d: date, hora: int = 12) -> str:
    return to_iso_utc(datetime(d.year, d.month, d.day, hora, 0, tzinfo=BOGOTA).astimezone(UTC))


def _producto(storage, pid, nombre="Bolso", *, stock=10, costo=50_000, precio=90_000, minimo=1,
              categoria="Bolsos", proveedor_id="", activo=True, creado=date(2026, 1, 1), color=""):
    with storage.transaction() as tx:
        productos = tx.read_sheet(schema.PRODUCTOS)
        fila = {
            "id": pid, "nombre": nombre, "categoria": categoria, "color": color, "talla_tamano": "",
            "proveedor_id": proveedor_id, "costo": costo, "precio": precio, "stock_minimo": minimo,
            "codigo_barras": pid, "activo": activo, "created_at": _iso_local(creado), "updated_at": "",
        }
        tx.write_sheet(schema.PRODUCTOS, pd.concat([productos, pd.DataFrame([fila])], ignore_index=True))
        st = tx.read_sheet(schema.STOCK)
        tx.write_sheet(schema.STOCK, pd.concat([st, pd.DataFrame([{
            "producto_id": pid, "sede_id": schema.SEDE_PRINCIPAL, "cantidad": stock,
            "created_at": "", "updated_at": "",
        }])], ignore_index=True))


def _venta(storage, pid, cantidad, dia: date, *, estado="completada", vid=None):
    vid = vid or f"V-{uuid.uuid4().hex[:8]}"
    with storage.transaction() as tx:
        ventas = tx.read_sheet(schema.VENTAS)
        fila = {c: "" for c in schema.columnas(schema.VENTAS)}
        fila.update({"id": vid, "fecha_hora_utc": _iso_local(dia), "estado": estado})
        tx.write_sheet(schema.VENTAS, pd.concat([ventas, pd.DataFrame([fila])], ignore_index=True))
        items = tx.read_sheet(schema.VENTA_ITEMS)
        item = {c: "" for c in schema.columnas(schema.VENTA_ITEMS)}
        item.update({"id": f"I-{vid}", "venta_id": vid, "producto_id": pid, "cantidad": cantidad})
        tx.write_sheet(schema.VENTA_ITEMS, pd.concat([items, pd.DataFrame([item])], ignore_index=True))


# ------------------------------------------------------------------ venta diaria
def test_venta_diaria_cuenta_solo_completadas_dentro_de_la_ventana(storage):
    _producto(storage, "P-1")
    _venta(storage, "P-1", 6, HOY)
    _venta(storage, "P-1", 9, HOY - timedelta(days=29))
    _venta(storage, "P-1", 100, HOY - timedelta(days=30))  # fuera de la ventana
    _venta(storage, "P-1", 50, HOY, estado="anulada")
    assert centro.venta_diaria(storage, HOY, 30) == {"P-1": 15 / 30}


def test_venta_diaria_negocio_nuevo_divide_entre_dias_reales_con_piso(storage):
    _producto(storage, "P-1", creado=HOY - timedelta(days=9))  # 10 días con productos
    _venta(storage, "P-1", 20, HOY)
    assert centro.venta_diaria(storage, HOY, 30)["P-1"] == pytest.approx(2.0)

    _producto(storage, "P-2", creado=HOY)  # primer producto de hoy: el piso es 7 días
    otro = type(storage)()
    _producto(otro, "P-2", creado=HOY)
    _venta(otro, "P-2", 14, HOY)
    assert centro.venta_diaria(otro, HOY, 30)["P-2"] == pytest.approx(2.0)


def test_venta_diaria_lee_meses_cerrados_del_archivo(storage):
    _producto(storage, "P-1")
    hace = HOY - timedelta(days=20)  # noviembre, ya cerrado: no está en las hojas vivas
    ventas = pd.DataFrame([{**{c: "" for c in schema.columnas(schema.VENTAS)},
                            "id": "V-OLD", "fecha_hora_utc": _iso_local(hace), "estado": "completada"}])
    items = pd.DataFrame([{**{c: "" for c in schema.columnas(schema.VENTA_ITEMS)},
                           "id": "I-OLD", "venta_id": "V-OLD", "producto_id": "P-1", "cantidad": 30}])
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer) as writer:
        ventas.to_excel(writer, sheet_name=schema.VENTAS, index=False)
        items.to_excel(writer, sheet_name=schema.VENTA_ITEMS, index=False)
    storage.archive_files[f"cierres/{hace:%Y-%m}.xlsx"] = buffer.getvalue()
    assert centro.venta_diaria(storage, HOY, 30) == {"P-1": 1.0}


def test_venta_diaria_sin_datos(storage):
    assert centro.venta_diaria(storage, HOY, 30) == {}
    assert centro.venta_diaria(storage, HOY, 0) == {}


# --------------------------------------------------------------- salud
def test_salud_alertas_cobertura_y_orden(storage):
    storage._sheets[schema.PROVEEDORES] = pd.DataFrame([{**{c: "" for c in schema.columnas(schema.PROVEEDORES)},
                                                         "id": "PR-1", "nombre": "Cueros del Valle"}])
    _producto(storage, "P-AGO", "Agotado", stock=0)
    _producto(storage, "P-RIE", "Riesgo", stock=6, proveedor_id="PR-1", color="Negro")
    _producto(storage, "P-MIN", "Mínimo", stock=3, minimo=5)
    _producto(storage, "P-PER", "Pérdida", costo=100_000, precio=90_000)
    _producto(storage, "P-MAR", "Margen", costo=85_000, precio=90_000)
    _producto(storage, "P-SOB", "Sobre", stock=200)
    _producto(storage, "P-SIN", "Quieto")
    _producto(storage, "P-OK", "Bien", stock=30)
    _producto(storage, "P-INA", "Inactivo", activo=False)
    _venta(storage, "P-RIE", 30, HOY)  # 1/día → 6 días
    _venta(storage, "P-SOB", 30, HOY)  # 1/día → 200 días
    _venta(storage, "P-OK", 30, HOY)  # 1/día → 30 días
    _venta(storage, "P-PER", 3, HOY)
    _venta(storage, "P-MAR", 3, HOY)
    _venta(storage, "P-MIN", 3, HOY)

    salud = centro.salud_inventario(storage, ADMIN, HOY)
    alertas = dict(zip(salud["producto_id"], salud["alerta"], strict=True))
    assert alertas == {
        "P-AGO": "Agotado", "P-RIE": "Se agota pronto", "P-MIN": "Bajo el mínimo", "P-PER": "Vende a pérdida",
        "P-MAR": "Margen bajo", "P-SOB": "Sobrestock", "P-SIN": "Sin ventas", "P-OK": "OK",
    }
    assert list(salud["producto_id"])[:2] == ["P-AGO", "P-RIE"]
    riesgo = salud.set_index("producto_id").loc["P-RIE"]
    assert riesgo["dias_cobertura"] == 6
    assert riesgo["se_agota"] == (HOY + timedelta(days=6)).isoformat()
    assert riesgo["proveedor"] == "Cueros del Valle"
    assert riesgo["nombre"] == "Riesgo (Negro)"
    assert riesgo["valor_costo"] == 6 * 50_000
    assert salud.set_index("producto_id").loc["P-SIN", "dias_cobertura"] is None or pd.isna(
        salud.set_index("producto_id").loc["P-SIN", "dias_cobertura"])

    r = centro.resumen_salud(salud)
    assert (r.productos, r.agotados, r.en_riesgo, r.bajo_minimo, r.sobrestock, r.margen_bajo) == (8, 1, 1, 1, 1, 2)
    assert r.valor_sobrestock == 200 * 50_000
    assert r.utilidad_potencial == r.valor_venta - r.valor_costo
    assert 0 <= r.puntaje < 100
    assert r.cobertura_mediana is not None


def test_salud_vacia_y_permisos(storage):
    assert centro.salud_inventario(storage, ADMIN, HOY).empty
    r = centro.resumen_salud(centro.salud_inventario(storage, ADMIN, HOY))
    assert r.puntaje == 0 and r.cobertura_mediana is None
    _producto(storage, "P-1", activo="False")
    assert centro.salud_inventario(storage, ADMIN, HOY).empty
    with pytest.raises(PermisoDenegadoError):
        centro.salud_inventario(storage, VENDEDOR, HOY)


# --------------------------------------------------------------- pedido
def test_pedido_sugerido_y_texto_para_whatsapp(storage):
    storage._sheets[schema.PROVEEDORES] = pd.DataFrame([{**{c: "" for c in schema.columnas(schema.PROVEEDORES)},
                                                         "id": "PR-1", "nombre": "Cueros del Valle"}])
    _producto(storage, "P-1", "Bolso", stock=5, minimo=2, proveedor_id="PR-1", costo=40_000)
    _producto(storage, "P-2", "Correa", stock=1, minimo=4, costo=10_000)  # sin ventas pero bajo mínimo
    _producto(storage, "P-3", "Quieto", stock=50, minimo=2)  # ni vende ni está bajo mínimo
    _venta(storage, "P-1", 60, HOY)  # 2/día

    pedido = centro.pedido_sugerido(centro.salud_inventario(storage, ADMIN, HOY), 30)
    filas = pedido.set_index("producto_id")
    assert set(filas.index) == {"P-1", "P-2"}
    assert filas.loc["P-1", "pedir"] == 55 and filas.loc["P-1", "costo_estimado"] == 55 * 40_000
    assert filas.loc["P-2", "pedir"] == 3 and filas.loc["P-2", "proveedor"] == "Sin proveedor"

    del_valle = pedido[pedido["proveedor"] == "Cueros del Valle"]
    texto = centro.texto_pedido(del_valle, "Demo SAVA Licencia", HOY, "Cueros del Valle")
    assert texto.startswith("Hola Cueros del Valle,")
    assert "• 55 und. de Bolso" in texto
    assert "12/12/2026" in texto and "$" in texto
    assert centro.texto_pedido(pedido, "", HOY, "Sin proveedor").startswith("Hola,\neste es el pedido de mi negocio")

    with pytest.raises(centro.CentroError):
        centro.pedido_sugerido(pedido, 0)


# --------------------------------------------------------------- kardex
def test_kardex_con_venta_real_y_toma(storage):
    _producto(storage, "P-1", stock=10)
    confirmar_venta(storage, ADMIN, str(uuid.uuid4()), [{"producto_id": "P-1", "cantidad": 3}],
                    [{"metodo": "efectivo", "monto": 270_000}], None, None, "tienda", None, "U-1", "Ana")
    centro.aplicar_conteo(storage, ADMIN, {"P-1": 5}, "Conteo de prueba", "U-1")
    hoy = now_utc().astimezone(BOGOTA).date()
    k = centro.kardex(storage, ADMIN, "P-1", hoy)
    assert list(k["movimiento"]) == ["Venta", "Ajuste por conteo"]
    assert list(k["salida"]) == [3, 2] and list(k["saldo"]) == [7, 5]
    assert k.iloc[1]["nota"] == "Conteo de prueba"
    assert centro.kardex(storage, ADMIN, "NO-EXISTE", hoy).empty
    with pytest.raises(PermisoDenegadoError):
        centro.kardex(storage, VENDEDOR, "P-1", hoy)


def test_kardex_apertura_no_cuenta_como_entrada(storage):
    with storage.transaction() as tx:
        movs = tx.read_sheet(schema.MOVIMIENTOS)
        filas = [{**{c: "" for c in schema.columnas(schema.MOVIMIENTOS)}, "id": "M-1", "producto_id": "P-1",
                  "fecha_hora_utc": _iso_local(HOY - timedelta(days=2)), "tipo": "apertura", "cantidad": 8,
                  "stock_antes": 0, "stock_despues": 8, "costo_unitario": 1000},
                 {**{c: "" for c in schema.columnas(schema.MOVIMIENTOS)}, "id": "M-2", "producto_id": "P-1",
                  "fecha_hora_utc": _iso_local(HOY), "tipo": "entrada", "cantidad": 4,
                  "stock_antes": 8, "stock_despues": 12, "costo_unitario": 1000}]
        tx.write_sheet(schema.MOVIMIENTOS, pd.concat([movs, pd.DataFrame(filas)], ignore_index=True))
    k = centro.kardex(storage, ADMIN, "P-1", HOY)
    assert list(k["entrada"]) == [0, 4] and list(k["saldo"]) == [8, 12]
    assert list(k["movimiento"]) == ["Saldo de apertura", "Entrada de mercancía"]


# --------------------------------------------------------------- toma de inventario
def test_toma_de_inventario_en_una_transaccion(storage):
    _producto(storage, "P-1", stock=10, costo=1_000)
    _producto(storage, "P-2", stock=4, costo=2_000)
    _producto(storage, "P-3", stock=7)
    plan = centro.planear_conteo(storage, ADMIN, {"P-1": 8, "P-2": 6, "P-3": 7})
    assert list(plan["producto_id"]) == ["P-1", "P-2"]
    assert list(plan["valor_diferencia"]) == [-2_000, 4_000]

    antes = storage.transacciones_confirmadas
    aplicado = centro.aplicar_conteo(storage, ADMIN, {"P-1": 8, "P-2": 6, "P-3": 7}, "Fin de mes", "U-1")
    assert len(aplicado) == 2
    assert storage.transacciones_confirmadas == antes + 1
    stock = storage.read_sheet(schema.STOCK).set_index("producto_id")["cantidad"].astype(int)
    assert stock.to_dict() == {"P-1": 8, "P-2": 6, "P-3": 7}
    movs = storage.read_sheet(schema.MOVIMIENTOS)
    assert list(movs["tipo"]) == ["ajuste_conteo", "ajuste_conteo"]
    assert list(movs["stock_antes"].astype(int)) == [10, 4]
    assert list(movs["stock_despues"].astype(int)) == [8, 6]
    auditoria = storage.read_sheet(schema.AUDITORIA)
    assert auditoria.iloc[-1]["accion"] == "toma_inventario"


def test_toma_producto_sin_fila_de_stock_la_crea(storage):
    _producto(storage, "P-1", stock=0)
    storage._sheets[schema.STOCK] = storage._sheets[schema.STOCK].iloc[0:0]
    centro.aplicar_conteo(storage, ADMIN, {"P-1": 3}, "Apareció en bodega", "U-1")
    assert int(storage.read_sheet(schema.STOCK).iloc[0]["cantidad"]) == 3


@pytest.mark.parametrize(
    ("conteos", "motivo"),
    [({"P-1": 8}, "  "), ({}, "Motivo"), ({"P-1": 10}, "Igual"), ({"P-1": -1}, "Negativo"),
     ({"P-1": 2.5}, "Decimal"), ({"NO": 1}, "No existe")],
)
def test_toma_rechaza_y_no_deja_nada_a_medias(storage, conteos, motivo):
    _producto(storage, "P-1", stock=10)
    with pytest.raises(centro.CentroError):
        centro.aplicar_conteo(storage, ADMIN, conteos, motivo, "U-1")
    assert storage.read_sheet(schema.MOVIMIENTOS).empty
    assert int(storage.read_sheet(schema.STOCK).iloc[0]["cantidad"]) == 10


def test_toma_solo_con_permiso_de_ajustar(storage):
    _producto(storage, "P-1")
    with pytest.raises(PermisoDenegadoError):
        centro.planear_conteo(storage, VENDEDOR, {"P-1": 1})
    with pytest.raises(PermisoDenegadoError):
        centro.aplicar_conteo(storage, VENDEDOR, {"P-1": 1}, "x", "U-2")


# --------------------------------------------------------------- precios
def test_precios_por_categoria_con_redondeo_y_auditoria(storage):
    _producto(storage, "P-1", "Bolso", precio=90_000, costo=50_000, categoria="Bolsos")
    _producto(storage, "P-2", "Correa", precio=21_000, costo=10_000, categoria="Correas")
    _producto(storage, "P-3", "Viejo", precio=10_000, categoria="Bolsos", activo=False)
    plan = centro.planear_precios(storage, ADMIN, ["Bolsos"], "5,5", redondeo=1000)
    assert list(plan["producto_id"]) == ["P-1"]
    assert plan.iloc[0]["precio_nuevo"] == 95_000  # 94.950 redondeado a mil
    assert plan.iloc[0]["margen_nuevo"] > plan.iloc[0]["margen_actual"]

    assert centro.aplicar_precios(storage, ADMIN, plan, "U-1") == 1
    productos = storage.read_sheet(schema.PRODUCTOS).set_index("id")
    assert int(productos.loc["P-1", "precio"]) == 95_000
    assert int(productos.loc["P-2", "precio"]) == 21_000
    assert storage.read_sheet(schema.AUDITORIA).iloc[-1]["accion"] == "cambio_precios"

    todos = centro.planear_precios(storage, ADMIN, None, -10, redondeo=1)
    assert set(todos["producto_id"]) == {"P-1", "P-2"}
    assert todos.set_index("producto_id").loc["P-2", "precio_nuevo"] == 18_900


def test_precios_no_guarda_si_cambio_mientras_tanto(storage):
    _producto(storage, "P-1", precio=90_000)
    plan = centro.planear_precios(storage, ADMIN, None, 10)
    with storage.transaction() as tx:
        p = tx.read_sheet(schema.PRODUCTOS)
        p.loc[p["id"] == "P-1", "precio"] = 80_000
        tx.write_sheet(schema.PRODUCTOS, p)
    with pytest.raises(centro.CentroError, match="cambió"):
        centro.aplicar_precios(storage, ADMIN, plan, "U-1")
    assert int(storage.read_sheet(schema.PRODUCTOS).iloc[0]["precio"]) == 80_000


@pytest.mark.parametrize(("porcentaje", "redondeo"), [("abc", 100), (-95, 100), (301, 100), (5, 7)])
def test_precios_valida_entradas(storage, porcentaje, redondeo):
    _producto(storage, "P-1")
    with pytest.raises(centro.CentroError):
        centro.planear_precios(storage, ADMIN, None, porcentaje, redondeo)


def test_precios_sin_cambios_y_permisos(storage):
    assert centro.planear_precios(storage, ADMIN, None, 5).empty
    _producto(storage, "P-1", precio=90_000)
    plan = centro.planear_precios(storage, ADMIN, None, 0)
    with pytest.raises(centro.CentroError):
        centro.aplicar_precios(storage, ADMIN, plan, "U-1")
    with pytest.raises(PermisoDenegadoError):
        centro.planear_precios(storage, VENDEDOR, None, 5)
    with pytest.raises(PermisoDenegadoError):
        centro.aplicar_precios(storage, VENDEDOR, plan, "U-1")


def test_fecha_local_hoy_usa_bogota():
    medianoche_utc = datetime(2026, 12, 13, 3, 0, tzinfo=UTC)  # 10 p. m. del 12 en Bogotá
    assert centro.fecha_local_hoy(medianoche_utc) == date(2026, 12, 12)
