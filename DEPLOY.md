# Despliegue · Demo de SAVA Stock Licencia

La app vive en Streamlit Community Cloud. El código (`SAVA-Stock-Licencia`) es **público** y la base
(`SAVA-Stock-Licencia-Database`) es **privada**. La app entra a la base con un token que se guarda
**solo** en los secrets de Streamlit.

## 1. Repositorio de datos

`GIUSEPPESAN21/SAVA-Stock-Licencia-Database`, privado. No hace falta subir nada: la app crea
`SAVA_LICENCIA_DB.xlsx` la primera vez que se abre con `DEMO_PUBLICA = "si"`.

## 2. Crear el token (fine-grained, nunca uno clásico)

1. https://github.com/settings/personal-access-tokens/new
2. Nombre: `sava-stock-licencia-demo`. Vencimiento: 1 año (anotar la fecha para renovarlo).
3. Resource owner: `GIUSEPPESAN21`.
4. Repository access: **Only select repositories** → `SAVA-Stock-Licencia-Database`.
5. Permissions → Repository permissions → **Contents: Read and write** (Metadata queda en solo lectura).
6. Generar y copiar el token (`github_pat_...`). No se vuelve a mostrar.

El token solo puede leer y escribir ese repositorio de datos: si se filtra, no da acceso al código ni a
otros clientes.

## 3. Crear la app en Streamlit Community Cloud

1. https://share.streamlit.io → **Create app** → *Deploy a public app from GitHub*.
2. Repository `GIUSEPPESAN21/SAVA-Stock-Licencia`, Branch `main`, Main file `app.py`.
3. App URL: `sava-stock-licencia` (queda `https://sava-stock-licencia.streamlit.app`).
4. Advanced settings → Python 3.12 → **Secrets**:

```toml
GITHUB_TOKEN = "github_pat_..."
GITHUB_REPO = "GIUSEPPESAN21/SAVA-Stock-Licencia-Database"
DEMO_PUBLICA = "si"
DEMO_CLAVE = "clave-de-la-demo"   # la escribe quien hace la demostración; no sale en pantalla
SESION_SECRETO = "cambia-esto"    # opcional: firma las sesiones de 12 horas (texto largo al azar)
```

`SESION_SECRETO` es opcional: sin él, la firma de las sesiones sale de los otros secrets. Si se cambia, todas las
sesiones abiertas se cierran y cada persona vuelve a entrar una vez.

5. Deploy y abrir la app una vez: la demo se arma sola (usuarios `admin.demo` y `vendedora.demo`,
   con la clave del secreto `DEMO_CLAVE`), se guarda en el repositorio privado y se renueva cada día. Ni los
   usuarios ni la clave aparecen en la portada. Si cambia `DEMO_CLAVE`, la demo se rehace sola al abrirla.

## 4. Para un cliente real

No se usa este repositorio: cada cliente tiene sus propios repositorios de código, base y archivo de
cierres (`GITHUB_REPO_ARCHIVE`), sin `DEMO_PUBLICA`, y su dueño crea los usuarios en el primer arranque.

## Lo que se ve de Streamlit

El programa oculta con CSS los íconos de arriba a la derecha. Lo que pone la plataforma fuera del
programa (la insignia con el perfil de quien desplegó la app y el botón *Manage app*, que solo ve el
dueño) no se puede quitar desde el código.

## Suspensión por inactividad

Community Cloud duerme las apps sin visitas. Antes de una demo, abrir la URL unos minutos antes.

## Después de cada actualización

Streamlit Cloud trae el código nuevo, pero puede seguir usando en memoria la versión vieja de los módulos ya
cargados (por ejemplo `core/sava.py`). Después de subir cambios a `main`, abra la app → **Manage app** → **⋮** →
**Reboot app**, y revise la pantalla de acceso y una pantalla interna.
