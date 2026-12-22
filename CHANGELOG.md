# Cambios

## Colores y tarjeta de SAVA · 2026-12-22
- Tarjeta de SAVA nueva: logo oficial en blanco, nombre, lema y botones de WhatsApp e Instagram, con una franja del color del negocio.

## 1.3.0 · 22-dic-2026
- **La portada de la demo ya no muestra usuarios ni clave.** La clave sale del secreto `DEMO_CLAVE`; al cambiarla (o si un
  visitante cambia la de un usuario) la demo se rehace sola.
- **Sin tablas tipo Excel**: inventario, análisis, kardex, pedidos, precios y registro se ven en tarjetas en todos los tamaños
  de pantalla. En la toma de inventario cada producto tiene su casilla «Contado», con buscador.
- Comparativo de planes: el color y el logo del negocio también vienen en Basic.

## 1.2.0 · 12-dic-2026
- **Centro de inventario** (nueva pestaña en Inventario, solo administración): salud del inventario con
  días que alcanza cada producto y fecha estimada en que se agota, plata en bodega y alertas; pedido
  sugerido por proveedor con texto para WhatsApp; kardex por producto que también lee meses cerrados;
  toma de inventario de muchos productos en una sola transacción; cambio de precios por categoría con
  vista previa, redondeo y auditoría.
- **Cobro seguro:** si el carrito pide más unidades de las que hay, Vender lo avisa con el nombre del
  producto y bloquea «Cobrar» (salvo que el negocio permita vender sin stock). El error de stock muestra
  el nombre del producto, no su código.
- La demo pública ahora repone mercancía los lunes y jueves (entradas ficticias). Antes casi todo quedaba
  agotado al final de los 30 días simulados; ahora se ven productos en riesgo, agotados y el pedido sugerido.
- Comparativo de planes al día: las cinco funciones nuevas aparecen en Stock y Licencia; `ventajas()`
  lista lo que un plan tiene y otro no.

## 1.1.0 · 9-dic-2026
- Página **Conozca SAVA**: quiénes somos, los tres planes (Basic, Stock y Licencia) con su nivel de funciones,
  tabla comparativa, servicios y contacto. Sin precios: la cotización va por WhatsApp.
- Marca «Licencia SAVA · todo incluido» en la barra lateral y logo «SL · SAVA Licencia».
- La demo publicada se rehace sola cuando cambia la versión de sus datos (nombre «Demo SAVA Licencia»).
- Se dejó de versionar el respaldo local de la base (`*.bak`).

## 1.0.0 · 9-dic-2026
- Demo pública de **SAVA Stock · licencia todo incluido** con un negocio ficticio («Demo SAVA Licencia», bolsos y
  accesorios) y marca de ejemplo (verde azulado y dorado, logo «SL»). Parte del programa de licencia de SAVA,
  sin datos, nombres, marcas, llaves de pago ni contactos de ningún cliente.
- Se quitaron las páginas de pago con llaves reales, las capturas de pantalla, el robot que mantenía
  activas las apps de clientes y su flujo de GitHub Actions.
- Modo `DEMO_PUBLICA`: usuarios ficticios visibles en el acceso (`admin.demo` y `vendedora.demo`), demo
  que se arma y se renueva sola cada día con 30 días de ventas, Ajustes bloqueado (solo respaldo e
  integridad) y botón «Quiero SAVA Stock Licencia» por WhatsApp.
- Base en el repositorio privado `SAVA-Stock-Licencia-Database` (`SAVA_LICENCIA_DB.xlsx`).
