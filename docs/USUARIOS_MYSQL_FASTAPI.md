# FastAPI con cuentas MySQL y catálogo MongoDB

## Alcance y estado

La aplicación admite dos repositorios de cuentas. Producción utiliza `USERS_STORE=mysql` para usuarios, preferencias, géneros/plataformas de preferencias, deseados, calificaciones, sesiones y registros. `USERS_STORE=mongo` conserva compatibilidad con el almacenamiento anterior; el código lo usa si falta el selector, pero el archivo de ejemplo indica explícitamente MySQL. No hay copia, sincronización ni fallback automático entre ambos motores.

Ambas APIs (`/usuarios`, `/calificaciones`, `/juegos` y los contratos `/interfaz/...`) usan el mismo repositorio seleccionado. Mantienen sus rutas, campos JSON, cookies HttpOnly, Bearer y comprobaciones de titularidad/roles. El catálogo, tiendas, ofertas y búsqueda permanecen en MongoDB; el backend combina sus juegos con las calificaciones SQL para calcular promedios, estadísticas, perfil y recomendaciones. Las reseñas públicas siguen usando el nombre `Jugador` y una lista explícita de campos públicos.

La ampliación y copia de cuentas ya fueron ejecutadas por el usuario, y Render se verificó con MySQL activo y escrituras reabiertas. Consulta [la constancia del cambio](ESTADO_PRODUCCION.md). No repetir el importador sobre ese destino: ahora contiene cuentas reales y exige un destino vacío para otra recuperación.

## Arquitectura

- `app/personas/__init__.py`: selección explícita del repositorio y errores de dominio.
- `app/personas/mongo.py`: operaciones MongoDB conservadas, sin simular una colección SQL.
- `app/personas/sql.py`: SQL parametrizado y transacciones por operación, transformación al contrato de documentos existente. PyMySQL se ejecuta en el threadpool de FastAPI, no en el event loop.
- `app/personas/http.py`: errores 503/409/422 sin mensajes privados del controlador y comprobación del esquema al arrancar.
- `mysql/conexion.py`: conexión privada y validación TLS, incluida identidad explícita detrás del proxy Railway.

Las operaciones SQL abren y cierran una conexión por transacción; no comparten una conexión entre hilos ni utilizan un pool global sin límites. El threadpool de Starlette acota las operaciones síncronas simultáneas (por defecto 40 por proceso). Dimensionar trabajadores y conexiones conjuntamente antes de escalar; no se verificó carga de producción. Los resúmenes del catálogo consultan las calificaciones agrupadas para el lote de juegos solicitado.

La edición de nombre y preferencias se confirma en una transacción. Los deseados conservan su unicidad; las reseñas conservan la restricción usuario/juego, medias estrellas y autoría. Las sesiones comprueban su vencimiento en cada solicitud y se revocan en ambas APIs al cerrar sesión. Al iniciar sesión se eliminan hasta 1000 sesiones vencidas mediante su índice; no se depende de un TTL de MongoDB. Desactivar la cuenta desde `/interfaz` conserva sus datos y revoca sesiones en una transacción. La eliminación física original respeta las cascadas SQL y conserva el actor original de la auditoría.

## Configuración privada

Instalar en la **terminal del BACKEND**, raíz del repositorio:

```powershell
.\.venv-interfaz\Scripts\python.exe -m pip install -r requirements-interfaz.lock.txt
```

Conservar MongoDB y JWT en `.env` y seleccionar el motor de cuentas allí o en las variables del proceso:

```dotenv
USERS_STORE=mysql
MIGRATION_READ_ONLY=false
```

`mysql` es la configuración vigente de las cuentas públicas y debe utilizarse también en los servidores locales que se conecten a esos datos. El selector se lee del entorno del backend (incluido `.env`), no de `.env.mysql`.

El repositorio SQL carga las variables privadas de `.env.mysql` en la raíz y luego las variables del proceso, que tienen prioridad. En producción puede omitirse ese archivo y configurar exclusivamente secretos del proveedor. Ejemplo, sin credenciales reales:

```dotenv
MYSQL_PUBLIC_URL=mysql://USUARIO:CONTRASENA@HOST_PUBLICO:PUERTO/BASE
MYSQL_TLS=required
MYSQL_SSL_CA=certificados/railway-ca.pem
MYSQL_TLS_SERVER_NAME=MySQL_Server_8.4.13_Auto_Generated_Server_Certificate
```

El nombre anterior es el que el usuario comprobó en este certificado concreto; verificar nuevamente si se recrea el servicio. La CA debe proceder de Railway autenticado. En Render usar una ruta absoluta hacia un archivo secreto montado con la CA y una cuenta MySQL de aplicación limitada al esquema. No usar `MYSQL_URL` interno de Railway desde Render. Ninguna variable MySQL debe llegar a Vercel, código React ni variables `VITE_*`. No publicar `.env.mysql` ni claves privadas.

El contenedor incorpora los módulos SQL y sus dependencias; `.dockerignore` permite únicamente código y excluye archivos `.env`, cachés y bytecode. No monta pruebas ni endpoints `__tests__` en producción. El proceso mantiene el usuario sin privilegios `gamefinder` (UID 10001) y pertenece también al grupo 1000 que Render documenta para leer archivos secretos montados; no cambia esos archivos a permisos públicos ni ejecuta la API como root.

## Verificar y ejecutar

Para la futura ejecución local con MySQL seleccionado y una configuración preparada, en la **terminal del BACKEND**:

```powershell
.\.venv-interfaz\Scripts\python.exe -m uvicorn main_interfaz:app --reload --port 8000
```

El arranque MySQL comprueba columnas y marcador de preparación, sin ejecutar DDL ni importar cuentas. Una configuración incorrecta impide arrancar; un fallo durante una solicitud produce 503 sin recurrir a las cuentas antiguas de MongoDB. `USERS_STORE` inválido también falla, sin elegir silenciosamente otro motor.

Lecturas de salud sin datos personales:

- `GET /interfaz/health/usuarios`: motor seleccionado y estado del almacenamiento de cuentas.
- `GET /interfaz/health/db`: conserva la comprobación MongoDB y añade `mysql`/`usuarios_store` cuando corresponde.
- `GET /interfaz/health/mysql-preparacion`: diagnóstico SQL de solo lectura, limitado a 10 solicitudes por minuto por IP, incluso antes de seleccionar MySQL para cuentas. No activa el almacenamiento ni modifica datos.

`MIGRATION_READ_ONLY=true` pausa las escrituras HTTP en ambas APIs y mantiene las lecturas; los endpoints de salud activos añaden `solo_lectura=true`. El valor predeterminado es `false`, y un valor distinto de `true`/`false` impide arrancar para evitar una pausa mal configurada. La pausa no sustituye detener otros escritores del origen ni esperar el drenaje de solicitudes anteriores; consultar el procedimiento de respaldo.

La incorporación de esta pausa se verificó con 243 pruebas de backend aprobadas y 3 omitidas, y 13 recorridos React/HTTP aprobados con MySQL local. Se comprobó que el modo activo no modifica usuarios, sesiones, deseados, reseñas ni catálogo; ambas APIs rechazan escrituras con 503, conservan CORS autorizado y permiten las lecturas. La comprobación SQL independiente también se probó antes de activar el repositorio MySQL. Esta verificación no activa la pausa pública ni copia cuentas reales.

El frontend sigue usando `VITE_API_URL` para FastAPI; no requiere una URL MySQL ni cambios de diseño. Sus comandos permanecen en la **terminal del FRONTEND**, carpeta `frontend`: `npm.cmd ci` y `npm.cmd run dev`.

## Pruebas aisladas

Las pruebas de backend SQL usan `MYSQL_TEST_ENV` con configuración privada **local**, host loopback y base de control con prefijo `gamefinder_test_`. Cada prueba crea su propia base, reproduce las cinco tablas aportadas por el usuario, prepara su ampliación y elimina exclusivamente esa base al terminar. Sin el archivo local las pruebas SQL se omiten; no sustituirlo por credenciales Railway.

```powershell
$env:MYSQL_TEST_ENV = "C:\ruta-privada\.env.mysql-pruebas"
.\.venv-interfaz\Scripts\python.exe -m pytest pruebas_interfaz -q
```

Para los recorridos React/HTTP con MySQL real local, en la **terminal del BACKEND**:

```powershell
$env:MYSQL_HTTP_TEST_ENV = "C:\ruta-privada\.env.mysql-pruebas"
.\.venv-interfaz\Scripts\python.exe -m scripts.probar_integracion
```

El ejecutor inicia FastAPI en loopback 8017, crea una base SQL única, utiliza catálogo sintético y limpia esa base al terminar. Se rechazan conexiones SQL remotas y URLs de producción. Sin `MYSQL_HTTP_TEST_ENV` conserva el modo de pruebas MongoDB anterior. Los precios del catálogo son sintéticos y las tasas de cambio se aíslan con datos de prueba explícitos. Estas pruebas ejecutan React/HTTP real, pero usan jsdom; no son pruebas visuales de navegador ni consultas a precios comerciales reales.

Se verificaron registro, credenciales, cuenta compartida entre APIs, persistencia de preferencias y deseados, recomendaciones, medias estrellas, promedios, permisos ajenos, auditoría, expiración, desactivación, cascadas, rollback de perfil inválido y fallos SQL sin fallback ni filtración de secretos. El catálogo MongoDB de estas pruebas es emulado; no se comprobó una conexión simultánea Railway/Atlas desde este entorno.

Resultados de esta integración: **223 pruebas de backend aprobadas y 3 omitidas**, y **13 recorridos React/HTTP aprobados** con cuentas en MySQL 8.4.13 local. Se comprobó además que una cuenta sintética copiada con el migrador puede iniciar sesión conservando ID, hash y relaciones. El contenedor se construyó y cargó ambas APIs, los módulos SQL y el esquema sin incluir `.env.mysql`. Para descargar dependencias durante esa construcción se montó temporalmente la CA del entorno mediante un secreto de BuildKit; el Dockerfile publicado no incorpora esa CA ni desactiva TLS. No son verificaciones de despliegue ni de cuentas reales de producción.

## Procedimiento de cambio de producción (ejecutado)

1. Respaldar y verificar restauración de MongoDB y MySQL. No confiar en que existan respaldos automáticos: el servicio Railway revisado no tenía horarios configurados.
2. Auditar el origen y el destino mediante [el migrador](MIGRACION_MYSQL.md), comprobar límites de longitud/decimales/fechas y resolver referencias o nombres equivalentes sin eliminar datos.
3. Detener temporalmente las escrituras de cuentas en todos los backends del origen. Crear y verificar un [respaldo cifrado](RESPALDO_CUENTAS.md) e importar ese mismo archivo con `--aplicar-respaldo` solamente si el destino sigue vacío y preparado; no crear cuentas de demostración antes de esta copia.
4. Comprobar conteos, IDs, hashes y relaciones. Probar acceso de una cuenta migrada en un entorno controlado antes de habilitar tráfico público.
5. Configurar los secretos SQL y `USERS_STORE=mysql` en el backend público y desplegar en una ventana revisada. Vercel sigue apuntando al mismo FastAPI.
6. Verificar salud de ambos motores y recorridos de la aplicación. Conservar el origen MongoDB para revisión; no borrar colecciones.

No existe una transacción distribuida entre MySQL y MongoDB. Una operación de catálogo y su registro SQL de auditoría se confirman por separado; un fallo de auditoría se comunica, pero no revierte la escritura MongoDB ya realizada. La eliminación física original de un juego también requiere ambos motores y no es atómica entre ellos. La interfaz conserva la desactivación reversible habitual. No hay sincronización continua: volver a MongoDB después de aceptar nuevas escrituras SQL exige reconciliación de esas escrituras, no solo cambiar `USERS_STORE`.
