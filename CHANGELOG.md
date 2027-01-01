# Cambios

## Tarjeta de SAVA integrada al programa · 1-ene-2027
- La tarjeta «Hecho por SAVA Software» toma fondo, borde, letra y botones de la paleta del programa y es más discreta. Ya no
  lleva grafito, verde de WhatsApp ni degradado de Instagram fijos. El logo va en negro sobre claro y en blanco sobre oscuro.

## La sesión se conserva al recargar · 2027-01-01
- En la nube, al recargar la página se volvía a pedir la clave: Streamlit Community Cloud no le pasa la cookie a la app. Ahora
  la lee el navegador (`core/ficha_navegador.py`) y el servidor la valida con la misma firma. «Salir» la sigue anulando.

## Datos de SAVA al día · 2027-01-01
- TikTok (@sava_soft) y YouTube (@savasoftware) llevan a las cuentas vigentes.
- La portada ya no muestra los íconos de Streamlit (compartir, GitHub) arriba a la derecha.
- SAVA NFC se presenta como chip con página web y pago Bre-B, sin reseñas de Google.
- Los planes dicen lo mismo en todos los programas: el color y el logo del negocio también vienen en Basic.

## Lema en la portada · 1-ene-2027
- La portada de acceso y «Conoce SAVA» muestran el lema «SAVA Lleva La Tecnología A Tu Negocio Para Hacerlo Crecer» en
  lugar de la frase anterior. Los botones y mensajes dicen «visita gratis». Una prueba impide que vuelvan los textos viejos.

## Sesión de 12 horas · 27-dic-2026
- **Ya no hay que iniciar sesión a cada rato.** La sesión dura **12 horas** desde que la persona entra y se mantiene
  aunque recargue la página, cierre la pestaña del celular o se corte la conexión con el servidor. Al entrar, el
  navegador guarda una ficha firmada (cookie) que no lleva la clave. A las 12 horas se cierra sola, aunque la estén
  usando.
- Sin uso, la sesión también aguanta 12 horas (antes 8). El valor viejo guardado en la base (480 minutos) se toma como
  12 horas; un valor distinto que haya elegido un administrador en Ajustes se respeta (entre 5 minutos y 12 horas).
- **Cerrar sesión** anula la ficha en el servidor y la borra del navegador. Cambiar o restablecer la clave, desactivar
  la cuenta o cambiarle el perfil invalida las fichas de todos sus dispositivos. El cambio obligatorio de clave se sigue
  pidiendo.

## 1.4.0 · 27-dic-2026
- **Escáner con la cámara del celular** (sin lector USB): en Vender agrega el producto a la cuenta; en Inventario busca,
  elige el producto en Entrada de mercancía y Conteo físico, y llena el código al crear un producto. Mismo componente
  de SAVA Stock y SAVA Basic (lector nativo del navegador o @zxing/library 0.23.0, Apache-2.0, copiado en el
  repositorio). Lee EAN-13, EAN-8, UPC-A, UPC-E y Code 128, incluidas las etiquetas internas «20xxxxxx».
- **«Cambio guardado» en cada guardado**: venta, entrada, conteo, productos, toma de inventario, precios, cuadre de caja,
  anulaciones, devoluciones, usuarios y ajustes dejan un aviso corto. Antes el mensaje verde se borraba al recargar la
  pantalla y no se alcanzaba a ver.
- **La nube se pone al día sola**: si se cayó internet y quedaron cambios sin subir, la app los vuelve a subir cada
  30 segundos como mínimo, sin esperar a otro guardado. Avisa una vez cuando la conexión se cae y cuando vuelve.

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
