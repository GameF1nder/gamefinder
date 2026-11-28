# Preparación de usuarios en MySQL y catálogo en MongoDB

El esquema, migrador y [repositorios SQL de ambas APIs](USUARIOS_MYSQL_FASTAPI.md) ya se utilizaron para copiar las cuentas y activar `USERS_STORE=mysql` en producción el 28 de noviembre de 2026. Consulta [el estado verificado](ESTADO_PRODUCCION.md). El procedimiento siguiente se conserva para auditoría y recuperación; no repetir la importación sobre la base activa. El código aún admite MongoDB para cuentas por compatibilidad, pero no sincroniza nuevas escrituras con el origen antiguo.

## Distribución de datos

| Destino | Entidades |
|---|---|
| MongoDB Atlas | Juegos, tiendas, ofertas y precios |
| MySQL | Usuarios, preferencias, géneros y plataformas de preferencias, deseados, calificaciones, sesiones y registros de administración |

`mysql/esquema.sql` requiere MySQL 8.0.16 o superior. Se verificó con MySQL 8.4.13. Usa InnoDB, claves foráneas entre entidades SQL, correo único sin distinguir mayúsculas y restricciones para presupuestos y puntuaciones de media estrella.

Los identificadores originales se conservan como cadenas de 24 caracteres. `juego_id` es una referencia lógica al `_id` de MongoDB: no existe una clave foránea física entre motores. El migrador conserva referencias históricas a juegos ausentes y comunica su cantidad. Los hashes bcrypt se copian exactamente; no se recuperan contraseñas ni se regeneran hashes. Los nombres y correos siguen siendo datos personales legibles para operaciones autorizadas; este esquema no añade cifrado de campo. Las fechas se almacenan en UTC. Las preferencias ausentes no producen una fila ficticia. Se conserva el actor original de registros cuyos usuarios ya no existen.

## Preparar Railway

1. Conectar Railway a las herramientas de trabajo o crear el servicio desde su panel. La conexión de GitHub por sí sola no crea MySQL.
2. Crear un servicio MySQL y comprobar versión, costo, almacenamiento y respaldos antes de usarlo con cuentas reales.
3. Habilitar acceso externo para FastAPI alojado en Render. Un dominio interno `railway.internal` no es accesible desde Render. Obtener la dirección TCP pública y verificar la configuración TLS real del servicio.
4. Guardar las credenciales como secretos privados del backend. Nunca colocarlas en Vercel, variables `VITE_*`, Git ni mensajes del chat. Configurar una cuenta de aplicación con permisos limitados, separada de la cuenta de migración con permisos DDL.

El cliente exige TLS con verificación del certificado y del nombre del servidor. Si Railway requiere una CA particular, configurar `MYSQL_SSL_CA`. Si el servicio no ofrece TLS verificable, resolver ese requisito antes de transferir datos; no desactivar la verificación para un servidor remoto. `MYSQL_TLS=disabled` se permite únicamente en loopback para pruebas.

### Certificado MySQL detrás del proxy público de Railway

En este servicio, el certificado de MySQL fue generado automáticamente y el usuario comprobó su identidad desde la consola de Railway:

```text
subject=CN=MySQL_Server_8.4.13_Auto_Generated_Server_Certificate
No extensions in certificate
```

El nombre del certificado difiere del proxy TCP `shortline.proxy.rlwy.net`. Añadir la CA resuelve la confianza de la cadena, pero no ese desacuerdo de identidad. El cliente admite separar explícitamente el destino TCP y la identidad TLS, **únicamente con una CA privada configurada**:

```dotenv
MYSQL_TLS=required
MYSQL_SSL_CA=certificados/railway-ca.pem
MYSQL_TLS_SERVER_NAME=MySQL_Server_8.4.13_Auto_Generated_Server_Certificate
```

La URL pública continúa indicando el proxy real. El contexto TLS exige TLS 1.2 o posterior, firma bajo esa CA e identidad coincidente con el nombre explícito; no desactiva la comprobación del certificado ni del nombre. Para este certificado sin SAN, Python usa el Common Name. El contexto se pasa directamente a PyMySQL, sin los argumentos alternativos que harían que el controlador lo reemplazara.

Obtener CA e identidad desde la consola autenticada de Railway; nunca deducir automáticamente una identidad confiable del certificado presentado por una conexión sin verificar. El archivo `ca.pem` es público y es distinto de `ca-key.pem`/`server-key.pem`, que son privados y no deben copiarse al proyecto. El cliente carga solamente esa CA en el contexto de identidad explícita, sin ampliar la confianza a las CA del sistema. Si se recrea MySQL o cambia su CA/certificado, comprobar nuevamente estos valores; la conexión debe fallar ante una identidad o CA diferentes.

Esta opción también sirve en el backend de producción con la CA montada como archivo privado y su ruta configurada mediante secretos. No trasladar la URL MySQL a Vercel ni a variables `VITE_*`. No se aplicaron cambios de producción como parte de esta corrección.

## Configuración y auditoría

Todos estos comandos corresponden a la **terminal del BACKEND**, en la raíz del repositorio, donde están `main_interfaz.py` y los archivos de requisitos. No corresponden a `frontend/`.

Instalar las dependencias adicionales en el entorno existente:

```powershell
.\.venv-interfaz\Scripts\python.exe -m pip install -r requirements-migracion-mysql.lock.txt
Copy-Item mysql\entorno.example .env.mysql
```

Completar `.env.mysql` localmente, sin compartirlo. Está excluido de Git. Admite `MYSQL_PUBLIC_URL`, luego `MYSQL_URL`, o los campos separados `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`. Las URLs admitidas usan `mysql://` sin parámetros de consulta. El origen usa `MONGO_URL` o `MONGODB_URI` y `MONGO_DB_NAME`. Las variables del proceso prevalecen sobre `.env.mysql`, que prevalece sobre `.env`.

La ejecución predeterminada solo lee MongoDB, valida documentos y muestra conteos. No conecta a MySQL ni muestra nombres, correos, hashes o cadenas de conexión:

```powershell
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --env-file .env.mysql
```

Se rechazan campos sin modelar, duplicados, referencias inválidas a usuarios, hashes incompatibles y puntuaciones o presupuestos inválidos. Revisar y resolver el diagnóstico antes de escribir. Los errores inesperados muestran tipo y código numérico, sin el mensaje del controlador que podría contener valores privados.

## Copia explícita y recuperación

Para la copia definitiva se recomienda el [respaldo cifrado y su recuperación](RESPALDO_CUENTAS.md). `--respaldar` crea y verifica el archivo; `--aplicar-respaldo` importa exactamente esa copia, sin volver a leer MongoDB. La lectura inicial de varias colecciones requiere detener las escrituras de cuentas durante la ventana de migración. La auditoría anterior no sustituye esa pausa.

**La copia de producción ya se realizó; no repetir sobre el destino activo.** Los siguientes comandos conservan el procedimiento de preparación de un destino nuevo, no se ejecutan al iniciar FastAPI. La copia efectuada en Railway utilizó la variante de respaldo cifrado descrita arriba.

```powershell
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --env-file .env.mysql --crear-esquema
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --env-file .env.mysql --aplicar
```

La preparación exige una base vacía, o una preparación anterior propia, reconocida por versión y huella del esquema. MySQL confirma DDL por separado; una preparación parcial se puede reanudar sin borrar tablas. La copia de datos exige tablas preparadas vacías, adquiere un bloqueo y escribe en una transacción: un fallo revierte todas sus inserciones. Una importación completada no se puede repetir para sobrescribir datos. No se eliminan documentos de MongoDB ni se añaden escrituras dobles.

Antes de la copia final: crear y verificar respaldos, detener las escrituras de usuarios durante una ventana de mantenimiento, auditar y copiar. Las lecturas de varias colecciones no son una instantánea transaccional conjunta; sin detener escrituras podrían quedar datos inconsistentes. Verificar cantidades, identificadores, hashes, relaciones y recorridos de la aplicación antes de habilitar escrituras SQL. Conservar MongoDB para revisión y recuperación. Una vuelta a MongoDB después de nuevas escrituras SQL requiere reconciliarlas; no basta con cambiar la conexión.

## Verificación ejecutada

Se ejecutaron pruebas con documentos sintéticos en MySQL real local: importación y conservación de identificadores y hashes, medias estrellas, unicidad de correos, claves foráneas, rollback por fallo, reanudación de preparación parcial y rechazo de tablas ajenas o copias repetidas. Las pruebas también comprueban el modo de auditoría predeterminado, la redacción de errores y los requisitos TLS.

`pruebas_interfaz/test_mysql_real.py` exige `MYSQL_TEST_ENV` apuntando a un archivo privado de configuración. Solo admite host loopback y una base con prefijo `gamefinder_test_`; crea una base única por prueba y elimina exclusivamente esa base al terminar. No admite una URL remota. Necesita una cuenta local con permisos para crear esas bases temporales.

```powershell
$env:MYSQL_TEST_ENV = "C:\ruta-privada\.env.mysql-pruebas"
.\.venv-interfaz\Scripts\python.exe -m pytest pruebas_interfaz/test_preparacion_mysql.py pruebas_interfaz/test_mysql_real.py -q
```

Sin la configuración local, las pruebas que requieren MySQL se omiten: eso no equivale a verificar Railway. Las suites usan bases locales sintéticas. Posteriormente, el usuario ejecutó la copia real desde su PC y se verificó la conexión conjunta Railway/Atlas desde el backend público; ver [el registro de producción](ESTADO_PRODUCCION.md).

## Seguimiento

Los repositorios de ambos contratos, la copia real y la activación pública están completados; consulta [la integración FastAPI](USUARIOS_MYSQL_FASTAPI.md). Quedan la comprobación manual de las cuentas por su titular y el respaldo periódico del MySQL activo con prueba de restauración. El origen MongoDB conservado no recibe las nuevas escrituras de cuentas.

## Adaptación de las cinco tablas existentes de Railway

El usuario facilitó los `SHOW CREATE TABLE` de `usuarios`, `preferencias`, `generos`, `preferencias_generos` y `lista_deseados`. La referencia se conserva en `mysql/esquema_railway_base.sql`; **no es una exportación completa de la base ni un respaldo de sus datos**. Esta variante se probó localmente reproduciendo esas estructuras. La conexión directa desde este entorno a Railway fue rechazada; el usuario ejecutó después la ampliación desde su PC y compartió el resultado correcto con las tablas vacías y una fila de control.

El preparador conserva los tipos originales: identificadores `CHAR(24)` con collation `utf8mb4_0900_ai_ci`, géneros con `INT` firmado, presupuestos `DECIMAL(10,2)`, nombres de hasta 100 caracteres y fechas de registro/deseados `DATETIME(3)` obligatorias. No intenta convertirlos a los del esquema de destino vacío.

Solo añade `usuarios.rol` y `usuarios.activo`, `preferencias_generos.posicion` y las tablas nuevas de plataformas, preferencias de plataformas, calificaciones, sesiones, registros y control de migración. `posicion` es nullable: una asociación anterior sin orden explícito conserva `NULL`; las asociaciones importadas reciben su posición original. Las cuentas que ya existen reciben rol `usuario` y estado activo; no se conceden permisos de administrador automáticamente ni se copian roles desde MongoDB sobre cuentas existentes.

Antes de cualquier DDL, verifica columnas base, tipos, collation, motor, unicidad, relaciones con borrado en cascada y las restricciones del presupuesto. Rechaza columnas o tablas no reconocidas, y ampliaciones anteriores que no tengan su marcador. La preparación aditiva admite registros existentes y no los elimina, aunque sus cambios DDL pueden bloquear brevemente las tablas. Crear un respaldo y usar una ventana de mantenimiento antes de aplicarla en Railway. No es una operación DDL transaccional: registra su versión y huella primero y permite reanudar una interrupción con la misma versión.

Comandos en la **terminal del BACKEND**, raíz del repositorio, después de instalar las dependencias y configurar `.env.mysql` privado:

```powershell
# Solo lee estructura y conteos SQL; no lee cuentas MongoDB.
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --env-file .env.mysql --auditar-destino

# Añade las piezas faltantes sin reemplazar las cinco tablas.
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --env-file .env.mysql --adaptar-esquema-existente
```

Usar esta segunda opción en lugar de `--crear-esquema` cuando están presentes las cinco tablas. No ejecutar manualmente `esquema_railway_base.sql` o `ampliacion_railway.sql`: el preparador debe auditar y registrar los pasos.

`--aplicar` reconoce ambos perfiles por su huella. **Sigue exigiendo todas las tablas de datos vacías**, incluidos géneros; no hace merge ni reemplaza usuarios del destino. Si existen datos, solo se puede preparar la estructura y luego diseñar una reconciliación explícita; no vaciar las tablas para forzar la importación. Para el perfil Railway, valida nombres de hasta 100 caracteres, fechas presentes con precisión de milisegundos e importes representables exactamente en `DECIMAL(10,2)`. Rechaza cualquier pérdida de precisión. La collation existente considera equivalentes ciertas variantes de mayúsculas y acentos: si dos correos o géneros entran en conflicto, la transacción revierte sin fusionarlos ni inventar nombres.

El preparador no cambia por sí mismo el motor de la API ni despliega servicios. Tras esa preparación, el usuario realizó la copia y se activó `USERS_STORE=mysql` en Render, según [el registro verificado](ESTADO_PRODUCCION.md). Conservar esa configuración para las cuentas actuales.
