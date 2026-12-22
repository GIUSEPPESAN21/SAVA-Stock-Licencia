"""Pestaña «Centro de inventario» de la vista Inventario (solo administración).

Solo interfaz: todos los cálculos y escrituras están en `core.centro`, que revalida permisos.
El pedido al proveedor se muestra para copiar: el programa no envía mensajes.
"""
from __future__ import annotations

import html
import logging
import secrets

import pandas as pd
import streamlit as st

from core import centro, schema
from core.money import format_cop
from core.permissions import PermisoDenegadoError, tiene_capacidad
from core.ui import (
    boton_ver_mas,
    card,
    chip_estado,
    estado_vacio,
    guia,
    kpi_card,
    limite_paginado,
    lista_tarjetas,
    md_seguro,
    titulo_seccion,
)
from views import ViewContext

logger = logging.getLogger(__name__)

SECCIONES = ("Salud", "Pedido", "Kardex", "Toma de inventario", "Precios")

_TONO_ALERTA = {
    "Agotado": "error",
    "Se agota pronto": "error",
    "Bajo el mínimo": "alerta",
    "Vende a pérdida": "error",
    "Margen bajo": "alerta",
    "Sobrestock": "alerta",
    "Sin ventas": "info",
    "OK": "exito",
}


def _error(exc: Exception, contexto: str) -> None:
    codigo = secrets.token_hex(4)
    logger.exception("Incidente %s en %s", codigo, contexto)
    st.error(f"Ocurrió un problema inesperado ({contexto}). Código de incidente: {codigo}. Intenta de nuevo.")


def render(ctx: ViewContext, rol: str) -> None:
    guia("inventario_centro")
    if not tiene_capacidad(rol, "ver_costos"):
        st.error("El Centro de inventario muestra costos: es solo para administradores.")
        return
    seccion = st.segmented_control(
        "Sección", SECCIONES, default=SECCIONES[0], key="centro_seccion", label_visibility="collapsed"
    ) or SECCIONES[0]
    hoy = centro.fecha_local_hoy()
    try:
        if seccion == "Salud":
            _salud(ctx, rol, hoy)
        elif seccion == "Pedido":
            _pedido(ctx, rol, hoy)
        elif seccion == "Kardex":
            _kardex(ctx, rol, hoy)
        elif seccion == "Toma de inventario":
            _toma(ctx, rol)
        else:
            _precios(ctx, rol)
    except PermisoDenegadoError:
        st.error("No tienes permiso para esta sección.")
    except Exception as exc:  # pragma: no cover - defensivo
        _error(exc, f"centro de inventario · {seccion}")


# ---------------------------------------------------------------------- salud
def _salud(ctx: ViewContext, rol: str, hoy) -> None:
    dias = st.select_slider("Historia de ventas para calcular el ritmo", options=[14, 30, 60, 90], value=30,
                            format_func=lambda d: f"{d} días", key="centro_dias_historia")
    salud = centro.salud_inventario(ctx.storage, rol, hoy, dias)
    if salud.empty:
        estado_vacio("Todavía no hay productos activos.", icono="inventory_2")
        return
    r = centro.resumen_salud(salud)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("Salud del inventario", f"{r.puntaje}/100", icono="health_and_safety")
    with c2:
        kpi_card("Plata en bodega (costo)", format_cop(r.valor_costo), icono="savings")
    with c3:
        kpi_card("Ganancia si vendes todo", format_cop(r.utilidad_potencial), icono="trending_up")
    with c4:
        mediana = f"{r.cobertura_mediana} días" if r.cobertura_mediana is not None else "—"
        kpi_card("Te alcanza (mediana)", mediana, icono="event_available")

    chips = [
        chip_estado(f"{r.agotados} agotados", "error" if r.agotados else "exito"),
        chip_estado(f"{r.en_riesgo} se agotan en {centro.DIAS_RIESGO} días", "error" if r.en_riesgo else "exito"),
        chip_estado(f"{r.bajo_minimo} bajo el mínimo", "alerta" if r.bajo_minimo else "exito"),
        chip_estado(f"{r.sobrestock} con sobrestock ({format_cop(r.valor_sobrestock)})",
                    "alerta" if r.sobrestock else "exito"),
        chip_estado(f"{r.margen_bajo} con margen bajo o pérdida", "alerta" if r.margen_bajo else "exito"),
    ]
    st.markdown(" ".join(chips), unsafe_allow_html=True)

    filtro = st.multiselect("Mostrar", centro.ALERTAS, default=[a for a in centro.ALERTAS if a != "OK"],
                            key="centro_filtro_alertas")
    vista = salud[salud["alerta"].isin(filtro)] if filtro else salud
    filas = []
    for f in vista.to_dict("records"):
        cobertura = f["dias_cobertura"]
        filas.append({
            **f,
            "alerta_html": chip_estado(f["alerta"], _TONO_ALERTA.get(f["alerta"], "info")),
            "alcanza": "—" if cobertura is None or pd.isna(cobertura) else f"{int(cobertura)} días",
            "margen": f"{f['margen_pct']} %",
        })
    with card(acento="superior", key="ot-card-centro-salud"):
        lista_tarjetas(
            filas,
            [{"clave": "alerta_html", "titulo": "Estado", "tipo": "html"},
             {"clave": "nombre", "titulo": "Producto", "destacar": True},
             {"clave": "stock", "titulo": "Stock", "tipo": "numero"},
             {"clave": "venta_diaria", "titulo": "Vende al día", "tipo": "numero"},
             {"clave": "alcanza", "titulo": "Alcanza para"},
             {"clave": "se_agota", "titulo": "Se agota"},
             {"clave": "margen", "titulo": "Margen", "tipo": "numero"},
             {"clave": "valor_costo", "titulo": "En bodega (costo)", "tipo": "dinero"}],
            vacio="Ningún producto con esos estados.",
            icono_vacio="task_alt",
        )
    st.caption(f"Ritmo de venta: unidades vendidas en los últimos {dias} días (también de meses cerrados). "
               "«Se agota» es una estimación si sigues vendiendo al mismo ritmo.")


# --------------------------------------------------------------------- pedido
def _pedido(ctx: ViewContext, rol: str, hoy) -> None:
    titulo_seccion("Pedido sugerido por proveedor")
    dias = st.slider("Días de venta que quieres cubrir", 7, 90, 30, step=1, key="centro_dias_pedido")
    pedido = centro.pedido_sugerido(centro.salud_inventario(ctx.storage, rol, hoy), dias)
    if pedido.empty:
        estado_vacio("No hace falta pedir nada para esos días.", icono="task_alt")
        return
    negocio = ctx.storage.get_config("negocio_nombre", "") or ""
    st.markdown(chip_estado(f"{len(pedido)} productos · {format_cop(int(pedido['costo_estimado'].sum()))} a costo",
                            "info", icono="local_shipping"), unsafe_allow_html=True)
    for indice, (proveedor, grupo) in enumerate(pedido.groupby("proveedor", sort=True)):
        with card(acento="izquierdo", key=f"ot-card-pedido-{indice}"):
            titulo_seccion(f"{html.escape(str(proveedor))} · {format_cop(int(grupo['costo_estimado'].sum()))}", centrado=False)
            lista_tarjetas(
                grupo.to_dict("records"),
                [{"clave": "nombre", "titulo": "Producto", "destacar": True},
                 {"clave": "stock", "titulo": "Hay", "tipo": "numero"},
                 {"clave": "objetivo", "titulo": "Debería haber", "tipo": "numero"},
                 {"clave": "pedir", "titulo": "Pedir", "tipo": "numero", "destacar": True},
                 {"clave": "costo_estimado", "titulo": "Costo aprox.", "tipo": "dinero"}],
            )
            st.caption("Copia el texto con el botón de la esquina y pégalo en el chat del proveedor.")
            st.code(centro.texto_pedido(grupo, negocio, hoy, str(proveedor)), language=None)


# --------------------------------------------------------------------- kardex
def _kardex(ctx: ViewContext, rol: str, hoy) -> None:
    titulo_seccion("Kardex por producto")
    productos = ctx.storage.read_sheet(schema.PRODUCTOS)
    if productos.empty:
        estado_vacio("Todavía no hay productos.", icono="inventory_2")
        return
    opciones = {f"{r['id']} · {r['nombre']}": str(r["id"]) for _, r in productos.iterrows()}
    c1, c2 = st.columns([3, 1])
    elegido = c1.selectbox("Producto", list(opciones), key="centro_kardex_producto")
    dias = c2.selectbox("Periodo", [30, 90, 180, 365], index=1, format_func=lambda d: f"Últimos {d} días",
                        key="centro_kardex_dias")
    k = centro.kardex(ctx.storage, rol, opciones[elegido], hoy, dias)
    if k.empty:
        estado_vacio("Este producto no tiene movimientos en ese periodo.", icono="history")
        return
    a, b, c = st.columns(3)
    a.metric("Entradas", int(k["entrada"].sum()))
    b.metric("Salidas", int(k["salida"].sum()))
    c.metric("Saldo actual", int(k["saldo"].iloc[-1]))
    with card(acento="superior", key="ot-card-centro-kardex"):
        lista_tarjetas(
            k.iloc[::-1].to_dict("records"),
            [{"clave": "fecha", "titulo": "Fecha"},
             {"clave": "movimiento", "titulo": "Movimiento", "destacar": True},
             {"clave": "referencia", "titulo": "Referencia"},
             {"clave": "entrada", "titulo": "Entra", "tipo": "numero"},
             {"clave": "salida", "titulo": "Sale", "tipo": "numero"},
             {"clave": "saldo", "titulo": "Saldo", "tipo": "numero", "destacar": True},
             {"clave": "nota", "titulo": "Nota"}],
        )
    st.caption("Lo más reciente arriba. El saldo es el stock que quedó después de cada movimiento.")


# ------------------------------------------------------------- toma de inventario
def _toma(ctx: ViewContext, rol: str) -> None:
    titulo_seccion("Toma de inventario completa")
    if not tiene_capacidad(rol, "ajustar_stock"):
        st.error("No tienes permiso para ajustar el inventario.")
        return
    productos = ctx.storage.read_sheet(schema.PRODUCTOS)
    salud = centro.salud_inventario(ctx.storage, rol, centro.fecha_local_hoy())
    if salud.empty or productos.empty:
        estado_vacio("Todavía no hay productos activos.", icono="inventory_2")
        return
    categorias = sorted(c for c in salud["categoria"].unique() if c)
    cat = st.selectbox("Categoría a contar", ["Todas", *categorias], key="centro_toma_categoria")
    base = salud if cat == "Todas" else salud[salud["categoria"] == cat]
    base = base.sort_values("nombre")[["producto_id", "nombre", "stock"]].reset_index(drop=True)
    texto = st.text_input("Buscar producto", placeholder="Nombre", key="centro_toma_buscar").strip().lower()
    if texto:
        base = base[base["nombre"].str.lower().str.contains(texto, regex=False)]
    st.caption("Escribe en «Contado» lo que hay de verdad. Deja vacío lo que no contaste.")
    contados: dict[str, int] = st.session_state.setdefault(_TOMA, {})
    _casillas_toma(base, contados, f"{cat}|{texto}")
    activos = set(salud["producto_id"].astype(str))
    conteos = {pid: n for pid, n in contados.items() if pid in activos}
    if not conteos:
        return
    plan = centro.planear_conteo(ctx.storage, rol, conteos)
    if plan.empty:
        st.success(f"Contaste {len(conteos)} productos y todos coinciden con el sistema.")
        return
    st.markdown(chip_estado(
        f"{len(plan)} diferencias · {int(plan['diferencia'].sum()):+d} und. · "
        f"{format_cop(int(plan['valor_diferencia'].sum()))} a costo", "alerta", icono="rule"),
        unsafe_allow_html=True)
    lista_tarjetas(plan.to_dict("records"),
               [{"clave": "nombre", "titulo": "Producto", "destacar": True},
                {"clave": "sistema", "titulo": "Sistema", "tipo": "numero"},
                {"clave": "contado", "titulo": "Contado", "tipo": "numero"},
                {"clave": "diferencia", "titulo": "Diferencia", "tipo": "numero", "destacar": True},
                {"clave": "valor_diferencia", "titulo": "Valor a costo", "tipo": "dinero"}])
    with st.form("centro_toma_form"):
        motivo = st.text_input("Motivo *", placeholder="Ej.: conteo de fin de mes")
        guardar = st.form_submit_button(f"Ajustar {len(plan)} productos", type="primary", icon=":material/fact_check:")
    if guardar:
        try:
            aplicado = centro.aplicar_conteo(ctx.storage, rol, conteos, motivo, getattr(ctx.usuario, "id", ""))
        except centro.CentroError as exc:
            st.error(str(exc))
            return
        st.toast(f"Toma guardada: {len(aplicado)} productos ajustados.", icon=":material/task_alt:")
        _olvidar_toma()
        ctx.rerun()


_TOMA = "centro_toma_contados"


def _anotar_conteo(pid: str) -> None:
    valor = st.session_state.get(f"centro_toma_{pid}")
    if valor is None:
        st.session_state[_TOMA].pop(pid, None)
    else:
        st.session_state[_TOMA][pid] = int(valor)


def _olvidar_toma() -> None:
    for pid in st.session_state.pop(_TOMA, {}):
        st.session_state.pop(f"centro_toma_{pid}", None)


def _casillas_toma(base: pd.DataFrame, contados: dict[str, int], filtro: str) -> None:
    """Una tarjeta por producto con su casilla «Contado». Lo escrito se conserva al cambiar de filtro o de página."""
    if base.empty:
        estado_vacio("Ningún producto con ese filtro.", icono="search_off")
        return
    limite = min(len(base), limite_paginado("centro_toma", filtro, paso=12))
    filas = list(base.head(limite).itertuples())
    for inicio in range(0, len(filas), 3):
        for columna, r in zip(st.columns(3), filas[inicio:inicio + 3], strict=False):
            pid = str(r.producto_id)
            with columna, st.container(border=True):
                st.markdown(f"**{md_seguro(r.nombre)}**")
                st.number_input(f"Contado (sistema: {int(r.stock)})", min_value=0, step=1, value=contados.get(pid),
                                placeholder="Sin contar", key=f"centro_toma_{pid}",
                                on_change=_anotar_conteo, args=(pid,))
    boton_ver_mas("centro_toma", len(base), limite)


# --------------------------------------------------------------------- precios
def _precios(ctx: ViewContext, rol: str) -> None:
    titulo_seccion("Cambio de precios por categoría")
    productos = ctx.storage.read_sheet(schema.PRODUCTOS)
    categorias = sorted({str(c) for c in productos.get("categoria", pd.Series(dtype=object)).dropna() if str(c)})
    c1, c2, c3 = st.columns([3, 1, 1])
    elegidas = c1.multiselect("Categorías (vacío = todas)", categorias, key="centro_precios_cat")
    porcentaje = c2.number_input("Cambio %", min_value=-89.0, max_value=300.0, value=5.0, step=0.5,
                                 key="centro_precios_pct")
    redondeo = c3.selectbox("Redondear a", centro.REDONDEOS, index=2, format_func=lambda v: format_cop(v),
                            key="centro_precios_red")
    try:
        plan = centro.planear_precios(ctx.storage, rol, elegidas or None, porcentaje, redondeo)
    except centro.CentroError as exc:
        st.error(str(exc))
        return
    cambios = plan[plan["precio_nuevo"] != plan["precio_actual"]]
    if cambios.empty:
        estado_vacio("Con ese cambio ningún precio se mueve.", icono="sell")
        return
    perdida = int((cambios["precio_nuevo"] < cambios["costo"]).sum())
    if perdida:
        st.warning(f"{perdida} productos quedarían por debajo del costo.")
    lista_tarjetas(cambios.assign(m_a=cambios["margen_actual"].map(lambda v: f"{v} %"),
                              m_n=cambios["margen_nuevo"].map(lambda v: f"{v} %")).to_dict("records"),
               [{"clave": "nombre", "titulo": "Producto", "destacar": True},
                {"clave": "categoria", "titulo": "Categoría"},
                {"clave": "precio_actual", "titulo": "Precio actual", "tipo": "dinero"},
                {"clave": "precio_nuevo", "titulo": "Precio nuevo", "tipo": "dinero", "destacar": True},
                {"clave": "m_a", "titulo": "Margen hoy", "tipo": "numero"},
                {"clave": "m_n", "titulo": "Margen nuevo", "tipo": "numero"}])
    confirmar = st.checkbox(f"Revisé la vista previa de {len(cambios)} precios", key="centro_precios_ok")
    if st.button("Guardar precios nuevos", type="primary", disabled=not confirmar, icon=":material/sell:",
                 key="centro_precios_guardar"):
        try:
            n = centro.aplicar_precios(ctx.storage, rol, plan, getattr(ctx.usuario, "id", ""))
        except centro.CentroError as exc:
            st.error(str(exc))
            return
        st.toast(f"Listo: {n} precios actualizados.", icon=":material/task_alt:")
        st.session_state.pop("centro_precios_ok", None)
        ctx.rerun()
