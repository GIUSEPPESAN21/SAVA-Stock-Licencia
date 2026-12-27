# Protocolo de seguridad de SAVA Software

Vigente desde el 18 de diciembre de 2026. Aplica a **todo** cambio en este repositorio y a toda app nueva de SAVA.
Un cambio que no pase esta lista no se une a `main`.

## Reportar un problema de seguridad

Si encuentras una falla, no abras un issue público. Escríbenos por WhatsApp a SAVA Software
(https://wa.me/573222074527) con el detalle. Respondemos en el horario de soporte.

## Lista obligatoria antes de unir a `main`

### 1. Secretos
- [ ] Ningún token, clave, PIN, contraseña ni llave aparece en el código, en las pruebas, en los commits ni en los mensajes de error. Solo viven en `st.secrets` (Streamlit Cloud) y en `.streamlit/secrets.toml` local, que está en `.gitignore`.
- [ ] Los ejemplos usan valores falsos evidentes (`"..."`, `"cambia-esto"`).
- [ ] Los tokens de GitHub son *fine-grained*, limitados al único repositorio de datos de la app, con permiso solo de *Contents* (lectura y escritura) y con fecha de vencimiento.
- [ ] Si un secreto se expone, aunque sea un minuto: se revoca y se crea uno nuevo **ese mismo día**; borrar el commit no basta.

### 2. Acceso y sesiones
- [ ] Cada página revisa el rol en la lógica (`core/`), no solo ocultando botones o menús.
- [ ] Claves guardadas solo como hash lento (PBKDF2, bcrypt). Nunca texto plano en la base.
- [ ] Comparaciones de claves y PIN en tiempo constante (`hmac.compare_digest`).
- [ ] Límite de intentos fallidos guardado en el servidor, no solo en la sesión del navegador.
- [ ] La sesión vence sola y el botón Salir la borra.

### 3. Entradas y salidas
- [ ] Todo texto libre pasa por la función de limpieza del repo antes de guardarse (evita fórmulas `=`, `+`, `-`, `@` en Excel y CSV).
- [ ] Todo valor dinámico dentro de HTML (`unsafe_allow_html`, `st.html`, páginas estáticas) pasa por `html.escape`.
- [ ] Archivos subidos: solo el tipo esperado (`type=["xlsx"]`), tamaño razonable, error amable si no se pueden leer.
- [ ] Toda llamada de red lleva `timeout`.
- [ ] Los errores que ve el usuario no muestran rutas, tokens ni trazas (`showErrorDetails = "none"`).

### 4. Datos personales (Ley 1581 de 2012)
- [ ] Solo se piden los datos necesarios para la tarea, con autorización registrada.
- [ ] Teléfonos, correos y nombres de clientes solo los ven los roles que los necesitan.
- [ ] Existe forma de borrar a una persona cuando lo pida.
- [ ] Ningún dato real de clientes en el repositorio público (ni en pruebas ni en capturas): los datos viven en el repositorio privado de datos.

### 5. Páginas de pago (Bre-B y similares)
- [ ] Llave, titular y monto solo se cambian por un commit revisado; la página no acepta parámetros que los modifiquen.
- [ ] Política de seguridad de contenido (CSP), sin scripts de terceros, sin redirecciones abiertas, `rel="noopener"` en enlaces externos.

### 6. Dependencias
- [ ] Versiones acotadas en `requirements.txt`.
- [ ] `pip-audit -r requirements.txt` sin vulnerabilidades conocidas (lo corre el flujo **Seguridad** en GitHub Actions).
- [ ] Las actualizaciones de Dependabot se revisan y se unen con las pruebas en verde.

### 7. Revisión y pruebas
- [ ] Todo cambio llega por rama y *pull request*, con `ruff check .` y `pytest` en verde.
- [ ] Cambios en acceso, pagos, datos personales o secretos llevan una prueba nueva que lo cubra.
- [ ] Después de unir a `main`, se reinicia la app en Streamlit Cloud (*Reboot app*) y se verifica que abra.

## Cámara y códigos de barras (dic-2026)

- **Cámara en vivo** (`views/escaner_web/`, el mismo componente de SAVA Stock y SAVA Basic): el permiso de la cámara lo
  pide el navegador y solo se usa cuando la persona activa «Escanear con la cámara del celular» y toca «Escanear». La
  imagen se decodifica en el mismo celular; al servidor **solo llega el texto del código** (máximo 40 caracteres). La
  cámara se apaga al leer, al cerrar o cambiar de pestaña y a los 90 segundos sin lectura. No se graba ni se guarda
  ninguna imagen. Funciona solo en https (Streamlit Cloud lo es). El componente solo acepta mensajes de su página.
- Lo leído se busca igual que lo que teclea el lector USB (`core.busqueda.producto_por_codigo`) y se muestra escapado
  (`md_seguro`).
- **Componente de terceros** copiado en el repositorio (sin CDN): `@zxing/library` 0.23.0, Apache-2.0, en
  `views/escaner_web/zxing-library-0.23.0.min.js`, con su licencia en `views/escaner_web/LICENSE-zxing-library.txt`.
  Detalle en `THIRD_PARTY_LICENSES.md`. No se agregó ninguna dependencia de Python.

## Avisos «Cambio guardado» y conexión con la nube (dic-2026)

- El aviso solo dice que algo quedó guardado y qué fue. Nunca muestra claves, tokens ni datos personales.
- Si quedaron cambios sin subir a la nube (se cayó internet), la app los vuelve a subir sola cada 30 segundos como
  mínimo, uno por servidor (no por pestaña), y nunca encima de un conflicto: el conflicto lo resuelve un administrador
  en Ajustes, como antes.

## Sesión de 12 horas en una cookie firmada (dic-2026)

- Al entrar, el navegador guarda la cookie `sava_licencia_sesion` con una **ficha firmada** (HMAC-SHA256,
  `core/sesion.py`). La ficha **no lleva la clave ni su hash**: lleva el id del usuario, el perfil, el `session_epoch`,
  una huella corta del hash de la clave, la hora de entrada y un número al azar. Se compara en tiempo constante
  (`hmac.compare_digest`) y se rechaza si mide más de 1024 caracteres o tiene otra forma.
- La llave de firma se deriva de los secrets del servidor (`SESION_SECRETO` si existe; si no, de los que ya usa la
  app). Nunca va en el código, en la URL ni en los registros. Sin secrets (en local), una al azar por proceso.
- Cookie con `path=/`, `SameSite=Lax`, `Secure` en https y `max-age` = lo que le queda a la sesión. La ficha nunca va
  en la URL ni en parámetros.
- Vence a las **12 horas** de haber entrado, aunque la usen. Sin uso, según Ajustes (por defecto 12 horas).
- «Cerrar sesión» la anula en el servidor (aunque el navegador la conserve) y la borra. Cambiar o restablecer la clave,
  desactivar la cuenta o cambiarle el perfil invalida todas sus fichas.

## Pasos de cuenta (los hace el dueño de SAVA)

- GitHub → Settings → *Code security*: activar *Dependabot alerts*, *Dependabot security updates*, *Secret scanning* y *Push protection*.
- GitHub → Settings → *Branches*: proteger `main` (pedir *pull request* y que pasen las pruebas).
- Streamlit Cloud → *Settings → Secrets*: revisar que solo estén los secretos que la app usa.
