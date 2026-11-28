# GameFinder

GameFinder permite descubrir videojuegos, buscar por género y plataforma, comparar precios y guardar preferencias personales. La interfaz está en español y permite visualizar importes en CLP, USD y EUR.

**Los precios son simulados y están guardados en MongoDB.** No son cotizaciones comerciales ni se actualizan automáticamente desde las tiendas. Las conversiones de moneda utilizan tasas de referencia y se identifican como aproximadas.

## Aplicación publicada

| Recurso | Dirección |
|---|---|
| Frontend | https://gamefinder-evaluacion.vercel.app |
| Backend FastAPI | https://gamefinder-api-uo0o.onrender.com |
| Swagger del contrato utilizado por React | https://gamefinder-api-uo0o.onrender.com/interfaz/docs |
| Salud de MongoDB y MySQL | https://gamefinder-api-uo0o.onrender.com/interfaz/health/db |
| Repositorio del equipo | https://github.com/GameF1nder/gamefinder |

El backend se actualizó el **28 de noviembre de 2026** al commit `14d76e5` de `main`. Se verificaron MongoDB y MySQL conectados, lecturas de catálogo/ofertas/reseñas, los tres campos de imágenes, CORS del frontend y el rechazo del perfil sin sesión. La ruta de precios externos ya no está disponible. El registro de esta publicación y la migración anterior están en [estado de producción](docs/ESTADO_PRODUCCION.md).

## Funcionalidades disponibles

- **Catálogo:** búsqueda combinable con filtros de género, plataforma y presupuesto; orden por título, precio o fecha y paginación cuando corresponde. Los filtros de precio utilizan importes almacenados en CLP.
- **Ficha del videojuego:** descripción, desarrollador, géneros, plataformas, fecha e información adicional cuando existe. Tarjetas, portadas verticales y fondos utilizan recursos separados.
- **Comparador:** precios simulados por tienda, plataforma y moneda. Resalta el menor importe comparable y permite visitar las tiendas. El usuario puede visualizar CLP, USD o EUR; si falla la conversión se conserva la moneda original.
- **Cuentas:** registro, inicio/cierre de sesión, perfil y edición de nombre y preferencias.
- **Deseados:** agregar, quitar y consultar juegos asociados al usuario, con persistencia después de cerrar sesión.
- **Reseñas:** publicar, consultar, editar y eliminar la propia; puntuaciones de **0,5 a 5 estrellas**, en pasos de media estrella. Los promedios se calculan con las calificaciones guardadas.
- **Recomendaciones:** filtros por géneros, plataformas y presupuesto de las preferencias, ordenados por precio. Actualmente no se calcula un puntaje de afinidad aprendido del historial ni se utiliza IA avanzada.
- **Perfil:** contadores, preferencias, últimas tres reseñas y últimas tres comparaciones, con acceso a las listas completas.
- **Avisos de precios:** comparan instantáneas de los deseados al abrir la web y periódicamente mientras está visible. Los avisos y el historial de juegos comparados se conservan en este navegador por cuenta; no se sincronizan entre dispositivos ni se envían por correo o push con la página cerrada.
- **Administración:** creación/edición de juegos, cambio de su estado activo, edición de las tres URLs de imágenes, creación/edición de tiendas y sus plataformas, gestión de ofertas y consulta de registros. El CRUD de tiendas también está disponible por API; el editor visual de tiendas no tiene botón de eliminación.
- **Interfaz adaptable:** navegación, fichas y formularios para escritorio y pantallas pequeñas. Las comprobaciones visuales realizadas en Chromium no garantizan compatibilidad con todos los dispositivos o navegadores.

## Arquitectura y persistencia

```text
React + TypeScript + Vite
          │ solicitudes /api
          ▼
FastAPI · main_interfaz:app · contrato /interfaz
          ├── MongoDB Atlas: juegos, tiendas y precios embebidos
          └── MySQL: cuentas y relaciones de usuario
```

Es un único backend Python: `main_interfaz.py` conserva la API original y monta el contrato que consume React bajo `/interfaz`. En desarrollo Vite reenvía `/api` a FastAPI. En producción lo hacen las reglas de Vercel, sin depender del proxy local de Vite.

| Almacenamiento | Información |
|---|---|
| MongoDB Atlas | Juegos, imágenes, plataformas del catálogo, tiendas y ofertas/precios por tienda/plataforma/moneda. |
| MySQL en Railway | Usuarios, preferencias, géneros y plataformas de preferencias, tablas intermedias, deseados, calificaciones, sesiones y registros. Incluye un marcador técnico de migración. |
| Navegador | Historial de comparaciones, instantáneas y avisos de precios, moneda y tema. |

Producción utiliza `USERS_STORE=mysql`. FastAPI resuelve las referencias `juego_id` de MySQL contra los identificadores de MongoDB; no existe una clave foránea entre los dos motores ni sincronización automática de las copias antiguas de cuentas. El modo `mongo` se conserva para compatibilidad y pruebas.

## Tecnologías

| Capa | Tecnologías |
|---|---|
| Frontend | React 19, TypeScript, Vite 8, Tailwind CSS 4. |
| Backend | Python 3.12, FastAPI, Pydantic 2, JWT y bcrypt. |
| Acceso a datos | Motor/PyMongo para MongoDB; PyMySQL para MySQL, con operaciones síncronas ejecutadas en el threadpool. |
| Verificación | pytest, HTTPX, Vitest y Testing Library; pruebas aisladas y recorridos React/HTTP. |
| Alojamiento | Vercel, Render, MongoDB Atlas y Railway. |

Las versiones exactas están en [package-lock.json](frontend/package-lock.json), [dependencias del backend](requirements-interfaz.lock.txt) y [dependencias de pruebas](requirements-pruebas-interfaz.lock.txt).

## Estructura del proyecto

```text
frontend/                  React, componentes, vistas y servicios HTTP
main_interfaz.py            Entrada que usa la aplicación publicada
main.py, app/               API original y repositorios de cuentas
integracion_frontend/       Contrato /interfaz, validación y lógica de negocio
app/personas/              Selección del almacenamiento de cuentas y acceso SQL/MongoDB
mysql/                     Esquemas, conexión TLS y herramientas de migración/respaldo
pruebas_interfaz/           Pruebas del backend y servidor aislado para integración
scripts/                   Diagnósticos y ejecutores de pruebas/migración
Dockerfile, render.yaml    Contenedor y plantilla de configuración de Render
frontend/vercel.json        Compilación, proxy /api y rutas SPA de producción
docs/                      Guías técnicas y registros de verificaciones
```

## Requisitos para ejecutar localmente

- Python **3.12** y Node.js **24 LTS**, con npm.
- MongoDB accesible y MySQL con el esquema de cuentas preparado; preferir bases de desarrollo para las pruebas manuales.
- Configuración privada de ambos motores, certificado CA/identidad TLS cuando corresponda y clave JWT.

El arranque no crea ni migra automáticamente las tablas SQL ni importa datos de ejemplo. Para una base nueva, seguir [la preparación y migración documentadas](docs/MIGRACION_MYSQL.md). La migración del entorno publicado ya se completó; no repetir la importación sobre ese destino.

### Instalación inicial del repositorio

Solo para una instalación nueva, en una terminal de VS Code:

```powershell
git clone https://github.com/GameF1nder/gamefinder.git
cd gamefinder
code .
```

Si el proyecto ya está abierto, usar sus carpetas existentes. El **backend está en la raíz**, no en una carpeta llamada `backend`.

### Terminal del BACKEND · raíz del repositorio · Windows/PowerShell

```powershell
py -3.12 -m venv .venv-interfaz
.\.venv-interfaz\Scripts\python.exe -m pip install -r requirements-interfaz.lock.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path .env.mysql)) { Copy-Item mysql/entorno.example .env.mysql }
```

Completar los archivos privados según la siguiente sección. Las copias condicionales conservan cualquier configuración que ya exista. Generar una clave JWT local y guardarla únicamente en el backend:

```powershell
.\.venv-interfaz\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Con las conexiones y el esquema preparados, arrancar en esa misma terminal:

```powershell
.\.venv-interfaz\Scripts\python.exe -m uvicorn main_interfaz:app --reload --port 8000
```

- API local: http://127.0.0.1:8000
- Swagger para React: http://127.0.0.1:8000/interfaz/docs
- Swagger de las rutas originales: http://127.0.0.1:8000/docs

### Terminal del FRONTEND · carpeta `frontend` · Windows/PowerShell

Abrir otra terminal desde la raíz:

```powershell
cd frontend
npm.cmd ci
```

En `frontend/.env.local`, definir únicamente la configuración del cliente y del proxy de desarrollo:

```dotenv
VITE_API_URL=/api
API_PROXY_TARGET=http://127.0.0.1:8000/interfaz
```

Arrancar en la terminal del frontend:

```powershell
npm.cmd run dev
```

Abrir http://localhost:5173. Se usa `npm.cmd` para evitar el bloqueo de `npm.ps1` en PowerShell. Para detener cada proceso, usar `Ctrl+C` en su terminal.

En Linux/macOS, crear el entorno con `python3.12 -m venv .venv-interfaz`, utilizar `.venv-interfaz/bin/python` en lugar de la ruta `Scripts` y ejecutar `npm` en lugar de `npm.cmd`. Se mantiene la misma separación de carpetas y archivos de configuración.

## Variables de entorno

### Backend · `.env` o secretos del proveedor

| Variable | Uso |
|---|---|
| `MONGODB_URI` | Conexión privada al catálogo. También se admite `MONGO_URL`; si ambas existen, `MONGO_URL` tiene prioridad. |
| `MONGO_DB_NAME` | Base MongoDB; el catálogo publicado usa `GameFinder`. |
| `JWT_SECRET_KEY` | Clave privada de al menos 32 caracteres. |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Duración configurada del token; el ejemplo utiliza 60 minutos. |
| `USERS_STORE` | `mysql` para las cuentas del entorno actual. |
| `MIGRATION_READ_ONLY` | `false` en operación normal; `true` pausa escrituras HTTP durante un procedimiento controlado. |
| `ENVIRONMENT` | `development` localmente; `production` al publicar. |
| `COOKIE_SECURE` | `false` solo en HTTP local; `true` en producción HTTPS. |
| `COOKIE_SAMESITE` | Según la topología del frontend/API. `none` requiere `COOKIE_SECURE=true`. |
| `CORS_ORIGINS` | Orígenes concretos separados por coma; incluir los usados por el frontend. No usar `*` con sesiones. |

### MySQL · `.env.mysql` o secretos del proveedor

| Variable | Uso |
|---|---|
| `MYSQL_PUBLIC_URL` | URL de conexión externa cuando MySQL está en Railway. |
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` | Alternativa a la URL; usar los datos privados del entorno correspondiente. |
| `MYSQL_TLS` | `required` para conexiones remotas. |
| `MYSQL_SSL_CA` | Ruta a la CA de confianza, montada como archivo secreto en producción cuando sea necesaria. |
| `MYSQL_TLS_SERVER_NAME` | Identidad comprobada del certificado cuando la conexión usa un proxy TCP con CA privada. No asumir que coincide con el hostname público. |

El entorno del proceso tiene prioridad sobre `.env.mysql`. Ver [configuración SQL y TLS](docs/USUARIOS_MYSQL_FASTAPI.md). Los ejemplos están en [.env.example](.env.example), [.env.production.example](.env.production.example) y [mysql/entorno.example](mysql/entorno.example).

### Frontend

`VITE_API_URL` es pública y llega al navegador. `API_PROXY_TARGET` solo configura el servidor Vite de desarrollo. No colocar conexiones MongoDB/MySQL, claves JWT ni credenciales en React o en variables `VITE_*`.

## API principal

Las siguientes rutas son relativas al contrato **`/interfaz`**. Las operaciones privadas aceptan sesión por cookie HttpOnly o Bearer. Registro e inicio de sesión son públicos; el registro no concede permisos administrativos.

| Recurso | Operaciones |
|---|---|
| Catálogo | `GET /juegos/catalogo`, `GET /juegos/filtros`, `GET /juegos/{id}`. |
| Juegos | `POST /juegos/`, `PUT /juegos/{id}`, `DELETE /juegos/{id}` para administradores. En este contrato, DELETE desactiva el juego. |
| Tiendas | `GET /tiendas/`, `GET /tiendas/{id}`; `POST /tiendas/`, `PUT /tiendas/{id}` y `DELETE /tiendas/{id}` administrativos. No se elimina una tienda con ofertas asociadas. |
| Ofertas | `GET /juegos/{id}/ofertas`; `POST /juegos/{id}/ofertas`, `PUT` y `DELETE /juegos/{id}/ofertas/{oferta_id}` administrativos. |
| Sesión y perfil | `POST /usuarios/`, `POST /usuarios/login`, `POST /usuarios/logout`, `GET /usuarios/me`, `PUT /usuarios/{id}`. |
| Deseados | `GET /usuarios/{id}/deseados`; `PUT` y `DELETE /usuarios/{id}/deseados/{juego_id}` para su titular. |
| Calificaciones | `POST /calificaciones/`, `GET /calificaciones/juego/{id}`, `GET /calificaciones/mia/{id}`, `PUT` y `DELETE /calificaciones/{id}` para su autor. |
| Recomendaciones | `GET /usuarios/{id}/recomendaciones` para su titular. |
| Perfil y avisos | `GET /usuarios/me/calificaciones`, `/usuarios/me/resumen-calificaciones` y `/usuarios/me/precios-deseados`. |
| Monedas | `GET /monedas/tasas`: tasas de referencia, no precios de videojuegos. |
| Administración | `GET /admin/juegos`, `/admin/juegos/{id}` y `/admin/registros`. |
| Salud | `GET /health/db`, `/health/usuarios` y `/health/mysql-preparacion`. |

Ejemplo de lectura pública: [catálogo paginado](https://gamefinder-api-uo0o.onrender.com/interfaz/juegos/catalogo?limit=24). Consultar [Swagger](https://gamefinder-api-uo0o.onrender.com/interfaz/docs) para cuerpos, parámetros, permisos y respuestas. Los routers originales se conservan para compatibilidad y pueden tener contratos diferentes.

Errores habituales: `401` sin sesión válida, `403` sin permisos u origen autorizado, `404` recurso inexistente, `409` conflicto/integridad, `422` entrada inválida, `429` límite de solicitudes y `503` almacenamiento no disponible o pausa de escrituras.

## Seguridad

Las contraseñas se procesan con bcrypt en el servidor. Las sesiones JWT se validan, vencen y se pueden revocar al cerrar sesión. Las cookies de sesión son HttpOnly y Secure en producción; el backend comprueba titularidad y roles. MySQL utiliza consultas parametrizadas y TLS para conexiones remotas.

El nombre y correo del titular se envían al navegador cuando son necesarios para mostrar su cuenta; no se afirma que los datos recibidos legítimamente sean invisibles en las herramientas de desarrollo. No versionar `.env`, `.env.mysql`, certificados privados ni respaldos de cuentas. Ver [seguridad y permisos](docs/SEGURIDAD_BACKEND.md).

## Pruebas y compilación

### Terminal del BACKEND · raíz

```powershell
.\.venv-interfaz\Scripts\python.exe -m pip install -r requirements-pruebas-interfaz.lock.txt
.\.venv-interfaz\Scripts\python.exe -m pytest pruebas_interfaz -q
.\.venv-interfaz\Scripts\python.exe -m scripts.probar_integracion
```

Por defecto se utilizan datos sintéticos y MongoDB emulado. Las pruebas que requieren MySQL real local se omiten si falta su configuración; no representan verificaciones contra la base publicada. El ejecutor de integración levanta FastAPI en el puerto 8017 y ejecuta React/HTTP con Vitest; no abre un navegador ni necesita el Vite de desarrollo.

Para MySQL real local o Atlas de pruebas, utilizar las variables y bases exclusivas documentadas en [pruebas SQL](docs/USUARIOS_MYSQL_FASTAPI.md) y [verificación MongoDB/Atlas](docs/PRUEBAS_MONGODB_ATLAS.md). No usar credenciales de producción en esos ejecutores.

### Terminal del FRONTEND · `frontend`

```powershell
npm.cmd test
npm.cmd run build
```

`build` valida TypeScript y genera `frontend/dist`. Los resultados históricos y sus condiciones están en las guías técnicas; las cantidades de pruebas dependen de la versión y de las bases habilitadas. Una compilación correcta no sustituye verificar autenticación, permisos, persistencia y uso real de la interfaz.

## Publicación

### Backend · Render

El servicio existente usa el [Dockerfile](Dockerfile) de la raíz, `main_interfaz:app`, el puerto proporcionado mediante `PORT` y `/interfaz/health/db` como comprobación de salud. Sus despliegues automáticos están desactivados: fusionar una PR no publica por sí solo el backend.

Para publicar una versión: revisar `main`, desplegar ese commit en Render conservando sus secretos y archivo CA, esperar el estado `live` y comprobar salud de ambos motores, Swagger, CORS y endpoints relevantes. Las tablas SQL se preparan mediante un procedimiento explícito; no se ejecutan migraciones automáticas al arrancar.

[render.yaml](render.yaml) es una plantilla inicial, no una exportación completa de los secretos y variables del servicio activo. Una instalación nueva debe configurar también MySQL, `USERS_STORE=mysql` y las opciones de sesión que correspondan. Ver [guía de despliegue](docs/DESPLIEGUE_RENDER_VERCEL.md).

### Frontend · Vercel

Configurar la raíz del proyecto como `frontend`, compilación `npm run build` y salida `dist`. [vercel.json](frontend/vercel.json) configura la aplicación SPA y el proxy `/api` hacia la URL pública de FastAPI. La configuración actual utiliza `VITE_API_URL=/api` y solicitudes al mismo origen.

Si cambia el backend o el dominio del frontend, actualizar las reglas de proxy y los orígenes autorizados. No configurar `API_PROXY_TARGET` como sustituto de las reglas de producción: el proxy de Vite solo se ejecuta en desarrollo.

## Límites y próximos pasos

- Mantener coherentes las plataformas de juegos, tiendas y ofertas. Registrar una tienda no prueba que venda todos los títulos ni que los precios simulados estén disponibles comercialmente.
- Las imágenes dependen de un CDN externo y mantienen un recurso de reemplazo cuando falla la carga.
- Historial de comparaciones y avisos locales no se comparten entre dispositivos.
- No hay flujo de compra/pago dentro de GameFinder ni recuperación de contraseña por correo implementada.
- Ampliar las pruebas en dispositivos físicos y navegadores; no se verificó una garantía de rendimiento bajo carga de producción.
- Mantener respaldos periódicos de MySQL y MongoDB, con pruebas de recuperación. Los datos originales de la migración no constituyen un respaldo actualizado del MySQL activo.
- Para la entrega académica, ensayar CRUD en ambos motores con datos propios de demostración y evidencias antes/después; mantener el informe, diagramas y API documentada alineados con la versión mostrada.

## Documentación técnica

| Tema | Guía |
|---|---|
| Estado público y migración previa | [Estado de producción](docs/ESTADO_PRODUCCION.md) |
| Cuentas MySQL y configuración TLS | [FastAPI + MySQL](docs/USUARIOS_MYSQL_FASTAPI.md) |
| Preparación y copia controlada de datos | [Migración MySQL](docs/MIGRACION_MYSQL.md) |
| Respaldo de cuentas | [Respaldo y recuperación](docs/RESPALDO_CUENTAS.md) |
| Precios simulados | [Modelo y generación](docs/PRECIOS_SIMULADOS.md) |
| Monedas | [Conversión de referencia](docs/MONEDAS.md) |
| Imágenes | [Recursos y composición](docs/IMAGENES_CATALOGO.md) |
| Seguridad | [Autenticación y permisos](docs/SEGURIDAD_BACKEND.md) |
| Pruebas de MongoDB/Atlas | [Preparación y ejecución](docs/PRUEBAS_MONGODB_ATLAS.md) |
| Publicación | [Render y Vercel](docs/DESPLIEGUE_RENDER_VERCEL.md) |
| Procedencia e integración inicial | [Historial de integración](docs/INTEGRACION_FRONTEND.md) |

Los documentos de integración y migración conservan registros de etapas anteriores. Para el funcionamiento vigente, tomar como referencia este README y la actualización más reciente del estado de producción.
