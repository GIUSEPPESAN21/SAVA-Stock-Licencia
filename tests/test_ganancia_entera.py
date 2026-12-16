"""Regresión: con devoluciones, la ganancia por producto debe seguir en pesos enteros.

Antes, sumar la ganancia devuelta con `Series.add(fill_value=0)` volvía la
columna decimal (p. ej. 33000.0) y la gráfica "Más ganancia" de Análisis
fallaba con DineroInvalidoError en `format_cop`.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from core.analytics import kpis_mes, kpis_semana
from core.money import format_cop
from core.permissions import ADMIN
from tests.fixtures_analytics import construir_storage, devolucion, devolucion_item, item, venta


def _storage_con_devolucion():
    return construir_storage(
        ventas=[
            venta("V1", "2026-11-0001", "2026-11-10T15:00:00+00:00", "2026-11-10", total=0),
        ],
        venta_items=[
            item("I1", "V1", "P1", "Bolso A", cantidad=2, precio_unitario=25_000, costo_unitario=8_500, total_linea=50_000),
            item("I2", "V1", "P2", "Correa B", cantidad=1, precio_unitario=40_000, costo_unitario=7_000, total_linea=40_000),
        ],
        devoluciones=[devolucion("D1", "DV-0001", "2026-11-0001", "2026-11-10T18:00:00+00:00", "2026-11-10", reembolso_monto=25_000)],
        # La devolución toca un producto que no está en las ventas del rango (P9)
        # y otro que sí (P1): así los índices no coinciden, como en la app real.
        devolucion_items=[
            devolucion_item("DI1", "D1", "P1", "Bolso A", cantidad=1, precio_unitario=25_000, costo_unitario=8_500),
            devolucion_item("DI2", "D1", "P9", "Gorra C", cantidad=1, precio_unitario=10_000, costo_unitario=4_000, destino="merma"),
        ],
    )


def test_ganancia_por_producto_queda_en_enteros_con_devoluciones():
    kpis = kpis_mes(_storage_con_devolucion(), date(2026, 11, 10), ADMIN)
    por_ganancia = kpis["por_ganancia"]
    assert por_ganancia, "debe haber productos en el top de ganancia"
    for fila in por_ganancia:
        assert type(fila["ganancia"]) is int, fila
    valores = {f["producto_id"]: f["ganancia"] for f in por_ganancia}
    assert valores["P2"] == 40_000 - 7_000
    # P1: 50.000 - 2*8.500 = 33.000; devuelve 1 a stock: -25.000 + 8.500
    assert valores["P1"] == 33_000 - 25_000 + 8_500


def test_grafica_de_ganancia_formatea_sin_error():
    """Imita lo que hace views/analisis._grafica_top con los registros."""
    for kpis in (
        kpis_mes(_storage_con_devolucion(), date(2026, 11, 10), ADMIN),
        kpis_semana(_storage_con_devolucion(), date(2026, 11, 10), ADMIN),
    ):
        df = pd.DataFrame(kpis["por_ganancia"])
        textos = [format_cop(v) for v in df["ganancia"]]
        assert all(t.startswith(("$", "-$")) for t in textos)
