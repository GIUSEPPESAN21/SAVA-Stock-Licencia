"""Centro de inventario de la Licencia: la bodega manejada con números.

- Salud del inventario: días que alcanza cada producto, fecha estimada en que se agota, plata en bodega
  a costo y a precio de venta, productos bajo el mínimo, sobrestock y márgenes bajos.
- Pedido sugerido por proveedor, con el texto listo para copiar en WhatsApp (el programa no envía nada).
- Kardex: historia de un producto con entradas, salidas y saldo, también de meses ya cerrados.
- Toma de inventario: el conteo físico de muchos productos aplicado en UNA transacción.
- Precios por categoría: subir o bajar en porcentaje con redondeo, con vista previa y auditoría.

Reglas: dinero en `int` COP; cortes de fecha en Bogotá; cada ajuste de stock deja su fila en
`movimientos` con stock antes y después; texto libre por `excel_safe`; cada función revalida el
permiso con `requerir` en su primera línea.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

import pandas as pd

from core import schema
from core.analytics import _cargar_periodo, _combinar_hoja, _entero, _filtrar_rango, _meses_en_rango, dia_bounds_utc
from core.excel_safe import excel_safe
from core.inventory import _nueva_fila_movimiento
from core.money import format_cop, round_half_up_pesos
from core.permissions import requerir
from core.seguridad import registrar_evento
from core.timeutil import BOGOTA, now_utc, to_iso_utc

__all__ = [
    "ALERTAS",
    "CentroError",
    "ResumenSalud",
    "venta_diaria",
    "salud_inventario",
    "resumen_salud",
    "pedido_sugerido",
    "texto_pedido",
    "kardex",
    "planear_conteo",
    "aplicar_conteo",
    "planear_precios",
    "aplicar_precios",
]

# Umbrales de las alertas (días de cobertura y margen).
DIAS_RIESGO = 7
DIAS_SOBRESTOCK = 90
MARGEN_BAJO_PCT = 15
# Un negocio que empezó hace poco no se divide entre 30 días: se usan los días reales, con este piso
# para que una sola venta del primer día no parezca una tendencia.
DIAS_MINIMOS_HISTORIA = 7

ALERTAS = (
    "Agotado",
    "Se agota pronto",
    "Bajo el mínimo",
    "Vende a pérdida",
    "Margen bajo",
    "Sobrestock",
    "Sin ventas",
    "OK",
)

TIPOS_LEGIBLES = {
    "apertura": "Saldo de apertura",
    "stock_inicial": "Stock inicial",
    "entrada": "Entrada de mercancía",
    "venta": "Venta",
    "devolucion": "Devolución",
    "anulacion": "Venta anulada",
    "ajuste_conteo": "Ajuste por conteo",
    "ajuste_manual": "Ajuste manual",
    "merma": "Merma",
}

REDONDEOS = (1, 50, 100, 500, 1000)


class CentroError(ValueError):
    """Error de negocio del Centro de inventario, con un mensaje para mostrar tal cual."""


# ------------------------------------------------------------------ utilidades
def _stock_por_producto(stock: pd.DataFrame) -> pd.Series:
    if stock.empty:
        return pd.Series(dtype="int64")
    return stock.assign(cantidad=_entero(stock["cantidad"])).groupby("producto_id")["cantidad"].sum()


def _texto(valor: Any) -> str:
    return "" if valor is None or pd.isna(valor) else str(valor)


def _activo(valor: Any) -> bool:
    """`activo` llega como bool, número o texto según de dónde venga la hoja."""
    if isinstance(valor, bool):
        return valor
    if valor is None or pd.isna(valor):
        return False
    if isinstance(valor, (int, float)):
        return valor != 0
    return str(valor).strip().lower() in {"true", "1", "1.0", "si", "sí", "verdadero"}


def _solo_activos(productos: pd.DataFrame) -> pd.DataFrame:
    if productos.empty:
        return productos
    return productos[productos["activo"].map(_activo)]


def _nombre(fila: Any) -> str:
    partes = [_texto(fila.get("nombre"))]
    extra = " ".join(p for p in (_texto(fila.get("color")), _texto(fila.get("talla_tamano"))) if p)
    return f"{partes[0]} ({extra})" if extra else partes[0]


def _proveedores(storage: Any) -> dict[str, str]:
    df = storage.read_sheet(schema.PROVEEDORES)
    if df.empty:
        return {}
    return {str(r["id"]): _texto(r["nombre"]) for _, r in df.iterrows()}


# ---------------------------------------------------------- salud del inventario
def venta_diaria(storage: Any, hoy: date, dias: int = 30) -> dict[str, float]:
    """Unidades vendidas por día en los últimos `dias` días (incluido hoy), por producto.

    Lee también los meses ya cerrados (archivo), porque el cierre de mes vacía las hojas vivas.
    Si el negocio lleva menos de `dias` días con productos, divide entre los días reales (mínimo 7).
    """
    if dias <= 0:
        return {}
    inicio_utc = dia_bounds_utc(hoy - timedelta(days=dias - 1))[0]
    fin_utc = dia_bounds_utc(hoy)[1]
    hojas = _cargar_periodo(storage, inicio_utc, fin_utc)
    ventas = hojas[schema.VENTAS]
    items = hojas[schema.VENTA_ITEMS]
    if ventas.empty or items.empty:
        return {}
    ventas = _filtrar_rango(ventas[ventas["estado"] == "completada"], inicio_utc, fin_utc)
    items = items[items["venta_id"].isin(set(ventas["id"]))]
    if items.empty:
        return {}
    unidades = items.assign(cantidad=_entero(items["cantidad"])).groupby("producto_id")["cantidad"].sum()

    divisor = dias
    productos = storage.read_sheet(schema.PRODUCTOS)
    if "created_at" in productos.columns and not productos.empty:
        fechas = pd.to_datetime(productos["created_at"], utc=True, errors="coerce").dropna()
        if not fechas.empty:
            primero = fechas.min().to_pydatetime().astimezone(BOGOTA).date()
            reales = (hoy - primero).days + 1
            divisor = max(min(dias, reales), min(DIAS_MINIMOS_HISTORIA, dias))
    return {str(pid): int(u) / divisor for pid, u in unidades.items() if int(u) > 0}


def _alerta(stock: int, minimo: int, cobertura: int | None, precio: int, costo: int, margen: int,
            vende: bool) -> str:
    if stock <= 0:
        return "Agotado"
    if vende and cobertura is not None and cobertura <= DIAS_RIESGO:
        return "Se agota pronto"
    if minimo > 0 and stock <= minimo:
        return "Bajo el mínimo"
    if costo > precio:
        return "Vende a pérdida"
    if margen < MARGEN_BAJO_PCT:
        return "Margen bajo"
    if vende and cobertura is not None and cobertura > DIAS_SOBRESTOCK:
        return "Sobrestock"
    if not vende:
        return "Sin ventas"
    return "OK"


COLUMNAS_SALUD = [
    "producto_id", "nombre", "categoria", "proveedor", "stock", "stock_minimo", "venta_diaria",
    "dias_cobertura", "se_agota", "costo", "precio", "margen_pct", "valor_costo", "valor_venta", "alerta",
]


def salud_inventario(storage: Any, rol: str, hoy: date, dias_historia: int = 30) -> pd.DataFrame:
    """Una fila por producto activo con cobertura, fecha estimada de agotamiento, valores y alerta.

    Ordenada de lo más urgente (agotados) a lo que está bien. Muestra costos: solo administración.
    """
    requerir(rol, "ver_costos")
    productos = storage.read_sheet(schema.PRODUCTOS)
    if productos.empty:
        return pd.DataFrame(columns=COLUMNAS_SALUD)
    productos = _solo_activos(productos)
    if productos.empty:
        return pd.DataFrame(columns=COLUMNAS_SALUD)
    stock = _stock_por_producto(storage.read_sheet(schema.STOCK))
    diaria = venta_diaria(storage, hoy, dias_historia)
    proveedores = _proveedores(storage)

    filas = []
    for _, r in productos.iterrows():
        pid = str(r["id"])
        cantidad = int(stock.get(pid, 0))
        minimo = int(pd.to_numeric(r.get("stock_minimo"), errors="coerce") or 0)
        precio = int(pd.to_numeric(r.get("precio"), errors="coerce") or 0)
        costo = int(pd.to_numeric(r.get("costo"), errors="coerce") or 0)
        vd = diaria.get(pid, 0.0)
        if cantidad <= 0:
            cobertura: int | None = 0
        elif vd > 0:
            cobertura = math.floor(cantidad / vd)
        else:
            cobertura = None
        se_agota = (hoy + timedelta(days=cobertura)).isoformat() if vd > 0 and cobertura is not None else ""
        margen = round((precio - costo) * 100 / precio) if precio > 0 else 0
        filas.append({
            "producto_id": pid,
            "nombre": _nombre(r),
            "categoria": _texto(r.get("categoria")),
            "proveedor": proveedores.get(_texto(r.get("proveedor_id")), ""),
            "stock": cantidad,
            "stock_minimo": minimo,
            "venta_diaria": round(vd, 2),
            "dias_cobertura": cobertura,
            "se_agota": se_agota,
            "costo": costo,
            "precio": precio,
            "margen_pct": margen,
            "valor_costo": max(cantidad, 0) * costo,
            "valor_venta": max(cantidad, 0) * precio,
            "alerta": _alerta(cantidad, minimo, cobertura, precio, costo, margen, vd > 0),
        })
    df = pd.DataFrame(filas, columns=COLUMNAS_SALUD)
    orden = {a: k for k, a in enumerate(ALERTAS)}
    df["_o"] = df["alerta"].map(orden)
    df["_c"] = df["dias_cobertura"].fillna(10**9)
    return df.sort_values(["_o", "_c", "nombre"]).drop(columns=["_o", "_c"]).reset_index(drop=True)


@dataclass
class ResumenSalud:
    productos: int
    valor_costo: int
    valor_venta: int
    utilidad_potencial: int
    agotados: int
    en_riesgo: int
    bajo_minimo: int
    sobrestock: int
    valor_sobrestock: int
    margen_bajo: int
    cobertura_mediana: int | None

    @property
    def puntaje(self) -> int:
        """Salud de 0 a 100: castiga agotados (doble), riesgo de quiebre, bajo mínimo, sobrestock y márgenes."""
        if self.productos == 0:
            return 0
        malos = self.agotados * 2 + self.en_riesgo + self.bajo_minimo + self.sobrestock + self.margen_bajo
        return max(0, 100 - round(malos * 100 / (self.productos * 2)))


def resumen_salud(salud: pd.DataFrame) -> ResumenSalud:
    if salud.empty:
        return ResumenSalud(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, None)
    vc, vv = int(salud["valor_costo"].sum()), int(salud["valor_venta"].sum())
    sobre = salud[salud["alerta"] == "Sobrestock"]
    coberturas = pd.to_numeric(salud["dias_cobertura"], errors="coerce").dropna()
    coberturas = coberturas[coberturas > 0]
    return ResumenSalud(
        productos=len(salud),
        valor_costo=vc,
        valor_venta=vv,
        utilidad_potencial=vv - vc,
        agotados=int((salud["alerta"] == "Agotado").sum()),
        en_riesgo=int((salud["alerta"] == "Se agota pronto").sum()),
        bajo_minimo=int((salud["alerta"] == "Bajo el mínimo").sum()),
        sobrestock=len(sobre),
        valor_sobrestock=int(sobre["valor_costo"].sum()),
        margen_bajo=int(salud["alerta"].isin(["Margen bajo", "Vende a pérdida"]).sum()),
        cobertura_mediana=int(coberturas.median()) if len(coberturas) else None,
    )


# ------------------------------------------------------------ pedido sugerido
COLUMNAS_PEDIDO = ["producto_id", "nombre", "proveedor", "stock", "objetivo", "pedir", "costo", "costo_estimado"]


def pedido_sugerido(salud: pd.DataFrame, dias_objetivo: int = 30) -> pd.DataFrame:
    """Cuánto pedir de cada producto para cubrir `dias_objetivo` días de venta, sin bajar del mínimo.

    Objetivo = el mayor entre (venta diaria × días) y el stock mínimo; se pide la diferencia con lo que hay.
    Solo entran productos que se venden o que están en o bajo su mínimo.
    """
    if not 1 <= dias_objetivo <= 180:
        raise CentroError("Los días a cubrir deben estar entre 1 y 180.")
    filas = []
    for r in salud.itertuples():
        vende = float(r.venta_diaria) > 0
        if not vende and int(r.stock) > int(r.stock_minimo):
            continue
        objetivo = max(math.ceil(float(r.venta_diaria) * dias_objetivo), int(r.stock_minimo))
        pedir = objetivo - max(int(r.stock), 0)
        if pedir <= 0:
            continue
        filas.append({
            "producto_id": r.producto_id, "nombre": r.nombre, "proveedor": r.proveedor or "Sin proveedor",
            "stock": int(r.stock), "objetivo": objetivo, "pedir": pedir, "costo": int(r.costo),
            "costo_estimado": pedir * int(r.costo),
        })
    df = pd.DataFrame(filas, columns=COLUMNAS_PEDIDO)
    return df.sort_values(["proveedor", "nombre"]).reset_index(drop=True)


def texto_pedido(pedido: pd.DataFrame, negocio: str, hoy: date, proveedor: str = "") -> str:
    """Pedido listo para copiar y pegar en WhatsApp. El programa no lo envía."""
    nombre_prov = excel_safe(proveedor or "", max_length=60, field_name="proveedor")
    if nombre_prov == "Sin proveedor":
        nombre_prov = ""
    saludo = f"Hola {nombre_prov}," if nombre_prov else "Hola,"
    negocio = excel_safe(negocio or "", max_length=80, field_name="negocio") or "mi negocio"
    lineas = [saludo, f"este es el pedido de {negocio} del {hoy:%d/%m/%Y}:", ""]
    for r in pedido.itertuples():
        lineas.append(f"• {int(r.pedir)} und. de {r.nombre}")
    lineas += ["", f"Total aproximado a costo: {format_cop(int(pedido['costo_estimado'].sum()))}.", "Gracias."]
    return "\n".join(lineas)


# ------------------------------------------------------------------- kardex
COLUMNAS_KARDEX = ["fecha", "movimiento", "referencia", "nota", "entrada", "salida", "saldo", "costo_unitario"]


def kardex(storage: Any, rol: str, producto_id: str, hoy: date, dias: int = 90) -> pd.DataFrame:
    """Movimientos de un producto en los últimos `dias` días, con entrada, salida y saldo después de cada uno.

    Incluye los meses ya cerrados (archivo). El saldo es el `stock_despues` que quedó guardado en cada
    movimiento, así que no depende de sumar desde el principio.
    """
    requerir(rol, "ver_costos")
    inicio_utc = dia_bounds_utc(hoy - timedelta(days=max(dias, 1) - 1))[0]
    fin_utc = dia_bounds_utc(hoy)[1]
    movs = _combinar_hoja(storage, schema.MOVIMIENTOS, _meses_en_rango(inicio_utc, fin_utc))
    if movs.empty:
        return pd.DataFrame(columns=COLUMNAS_KARDEX)
    m = movs[movs["producto_id"].astype(str) == str(producto_id)]
    m = _filtrar_rango(m, inicio_utc, fin_utc)
    if m.empty:
        return pd.DataFrame(columns=COLUMNAS_KARDEX)
    m = m.assign(_ts=pd.to_datetime(m["fecha_hora_utc"], utc=True, errors="coerce"))
    m = m.sort_values(["_ts", "id"]).reset_index(drop=True)
    cant = _entero(m["cantidad"])
    fechas = m["_ts"].map(lambda t: t.to_pydatetime().astimezone(BOGOTA).strftime("%Y-%m-%d %H:%M") if pd.notna(t) else "")
    # La apertura de un mes nuevo repite el saldo que ya había: no es entrada ni salida.
    es_apertura = m["tipo"] == "apertura"
    return pd.DataFrame({
        "fecha": fechas,
        "movimiento": m["tipo"].map(lambda t: TIPOS_LEGIBLES.get(str(t), str(t))),
        "referencia": m["ref_id"].map(_texto),
        "nota": m["nota"].map(_texto),
        "entrada": cant.clip(lower=0).where(~es_apertura, 0),
        "salida": (-cant).clip(lower=0).where(~es_apertura, 0),
        "saldo": _entero(m["stock_despues"]),
        "costo_unitario": _entero(m["costo_unitario"]),
    })[COLUMNAS_KARDEX]


# ------------------------------------------------------------ toma de inventario
COLUMNAS_CONTEO = ["producto_id", "nombre", "sistema", "contado", "diferencia", "valor_diferencia"]


def _validar_conteos(conteos: dict[str, int]) -> None:
    for pid, contado in conteos.items():
        if isinstance(contado, bool) or not isinstance(contado, int) or contado < 0:
            raise CentroError(f"El conteo de {pid} debe ser un número entero de 0 o más.")


def _plan_conteo(productos: pd.DataFrame, stock_df: pd.DataFrame, conteos: dict[str, int],
                 sede_id: str) -> pd.DataFrame:
    _validar_conteos(conteos)
    por_id = productos.set_index(productos["id"].astype(str))
    stock_sede = stock_df[stock_df["sede_id"] == sede_id] if not stock_df.empty else stock_df
    sistema = _stock_por_producto(stock_sede)
    filas = []
    for pid, contado in conteos.items():
        if str(pid) not in por_id.index:
            raise CentroError(f"No existe el producto {pid}.")
        r = por_id.loc[str(pid)]
        actual = int(sistema.get(str(pid), 0))
        dif = contado - actual
        if dif:
            costo = int(pd.to_numeric(r.get("costo"), errors="coerce") or 0)
            filas.append({"producto_id": str(pid), "nombre": _nombre(r), "sistema": actual, "contado": contado,
                          "diferencia": dif, "valor_diferencia": dif * costo})
    return pd.DataFrame(filas, columns=COLUMNAS_CONTEO)


def planear_conteo(storage: Any, rol: str, conteos: dict[str, int],
                   sede_id: str = schema.SEDE_PRINCIPAL) -> pd.DataFrame:
    """Diferencias entre el sistema y lo contado (solo los productos contados que no cuadran)."""
    requerir(rol, "ajustar_stock")
    return _plan_conteo(storage.read_sheet(schema.PRODUCTOS), storage.read_sheet(schema.STOCK), conteos, sede_id)


def aplicar_conteo(storage: Any, rol: str, conteos: dict[str, int], motivo: str, usuario_id: str,
                   sede_id: str = schema.SEDE_PRINCIPAL) -> pd.DataFrame:
    """Aplica la toma de inventario en UNA transacción: o quedan todos los ajustes o ninguno.

    El stock se vuelve a leer dentro de la transacción, así una venta hecha mientras se contaba no se
    pierde. Cada ajuste deja un movimiento "ajuste_conteo" con stock antes y después, y queda un evento
    en auditoría. Devuelve el plan aplicado.
    """
    requerir(rol, "ajustar_stock")
    motivo_safe = excel_safe(motivo or "", max_length=300, field_name="motivo")
    if not motivo_safe:
        raise CentroError("Escribe el motivo de la toma de inventario (por ejemplo: conteo de fin de mes).")
    if not conteos:
        raise CentroError("No hay productos contados.")
    with storage.transaction() as tx:
        stock_df = tx.read_sheet(schema.STOCK)
        plan = _plan_conteo(tx.read_sheet(schema.PRODUCTOS), stock_df, conteos, sede_id)
        if plan.empty:
            raise CentroError("Lo contado es igual al sistema; no hay nada que ajustar.")
        ahora = to_iso_utc(now_utc())
        movimientos = tx.read_sheet(schema.MOVIMIENTOS)
        nuevas = []
        for r in plan.itertuples():
            coincide = (stock_df["producto_id"].astype(str) == r.producto_id) & (stock_df["sede_id"] == sede_id)
            if coincide.any():
                stock_df.loc[coincide, "cantidad"] = int(r.contado)
                stock_df.loc[coincide, "updated_at"] = ahora
            else:
                stock_df = pd.concat([stock_df, pd.DataFrame([{
                    "producto_id": r.producto_id, "sede_id": sede_id, "cantidad": int(r.contado),
                    "created_at": ahora, "updated_at": ahora,
                }])], ignore_index=True)
            mov_id = f"MOV-{tx.next_counter('movimientos'):08d}"
            nuevas.append(_nueva_fila_movimiento(
                mov_id=mov_id, ahora=ahora, producto_id=r.producto_id, sede_id=sede_id, tipo="ajuste_conteo",
                cantidad=int(r.diferencia), stock_antes=int(r.sistema), stock_despues=int(r.contado),
                costo_unitario=0, ref_tipo="toma_inventario", ref_id=mov_id, usuario_id=usuario_id,
                nota=motivo_safe,
            ))
        tx.write_sheet(schema.STOCK, stock_df)
        tx.write_sheet(schema.MOVIMIENTOS, pd.concat([movimientos, pd.DataFrame(nuevas)], ignore_index=True))
        registrar_evento(tx, usuario_id, "toma_inventario",
                         f"{len(plan)} productos ajustados; diferencia {int(plan['diferencia'].sum())} und. "
                         f"({format_cop(int(plan['valor_diferencia'].sum()))} a costo). Motivo: {motivo_safe}")
    return plan


# -------------------------------------------------------- precios por categoría
COLUMNAS_PRECIOS = ["producto_id", "nombre", "categoria", "costo", "precio_actual", "precio_nuevo",
                    "margen_actual", "margen_nuevo"]


def _redondear(valor: Decimal, multiplo: int) -> int:
    if multiplo <= 1:
        return round_half_up_pesos(valor)
    return int((valor / multiplo).to_integral_value(rounding=ROUND_HALF_UP)) * multiplo


def _porcentaje(porcentaje: object) -> Decimal:
    try:
        p = Decimal(str(porcentaje).replace(",", ".").strip())
    except InvalidOperation as exc:
        raise CentroError("El porcentaje debe ser un número, por ejemplo 5 o -3,5.") from exc
    if not p.is_finite() or p <= -90 or p > 300:
        raise CentroError("El porcentaje debe estar entre -90 % y 300 %.")
    return p


def _margen(precio: int, costo: int) -> int:
    return round((precio - costo) * 100 / precio) if precio else 0


def planear_precios(storage: Any, rol: str, categorias: list[str] | None, porcentaje: object,
                    redondeo: int = 100) -> pd.DataFrame:
    """Vista previa del cambio de precios: actual, nuevo y margen antes y después. No guarda nada."""
    requerir(rol, "gestionar_inventario")
    if redondeo not in REDONDEOS:
        raise CentroError("El redondeo debe ser a 1, 50, 100, 500 o 1.000 pesos.")
    factor = (Decimal(100) + _porcentaje(porcentaje)) / Decimal(100)
    productos = storage.read_sheet(schema.PRODUCTOS)
    if productos.empty:
        return pd.DataFrame(columns=COLUMNAS_PRECIOS)
    df = _solo_activos(productos)
    if categorias:
        df = df[df["categoria"].isin(categorias)]
    filas = []
    for _, r in df.iterrows():
        actual = int(pd.to_numeric(r.get("precio"), errors="coerce") or 0)
        costo = int(pd.to_numeric(r.get("costo"), errors="coerce") or 0)
        nuevo = max(_redondear(Decimal(actual) * factor, redondeo), 1) if actual > 0 else 0
        filas.append({
            "producto_id": str(r["id"]), "nombre": _nombre(r), "categoria": _texto(r.get("categoria")),
            "costo": costo, "precio_actual": actual, "precio_nuevo": nuevo,
            "margen_actual": _margen(actual, costo), "margen_nuevo": _margen(nuevo, costo),
        })
    return pd.DataFrame(filas, columns=COLUMNAS_PRECIOS)


def aplicar_precios(storage: Any, rol: str, plan: pd.DataFrame, usuario_id: str) -> int:
    """Guarda los precios nuevos de la vista previa en UNA transacción, con auditoría. Devuelve cuántos cambiaron.

    Si un precio cambió por otro lado después de la vista previa, no se guarda nada.
    """
    requerir(rol, "gestionar_inventario")
    cambios = plan[plan["precio_nuevo"] != plan["precio_actual"]]
    if cambios.empty:
        raise CentroError("Los precios nuevos son iguales a los actuales; no hay nada que guardar.")
    if (cambios["precio_nuevo"] <= 0).any():
        raise CentroError("Ningún precio puede quedar en cero.")
    with storage.transaction() as tx:
        productos = tx.read_sheet(schema.PRODUCTOS)
        ahora = to_iso_utc(now_utc())
        for r in cambios.itertuples():
            mask = productos["id"].astype(str) == str(r.producto_id)
            if not mask.any():
                raise CentroError(f"No existe el producto {r.producto_id}.")
            actual = int(pd.to_numeric(productos.loc[mask, "precio"].iloc[0], errors="coerce") or 0)
            if actual != int(r.precio_actual):
                raise CentroError(f"El precio de {r.nombre} cambió mientras tanto. Vuelve a calcular.")
            productos.loc[mask, "precio"] = int(r.precio_nuevo)
            productos.loc[mask, "updated_at"] = ahora
        tx.write_sheet(schema.PRODUCTOS, productos)
        categorias = ", ".join(sorted({str(c) for c in cambios["categoria"] if c})) or "sin categoría"
        registrar_evento(tx, usuario_id, "cambio_precios",
                         f"{len(cambios)} productos ({categorias}).")
    return len(cambios)


def fecha_local_hoy(ahora: datetime | None = None) -> date:
    """Fecha de hoy en Bogotá (para la interfaz)."""
    return (ahora or now_utc()).astimezone(BOGOTA).date()
