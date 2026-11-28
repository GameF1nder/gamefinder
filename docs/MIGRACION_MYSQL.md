# Preparación de usuarios en MySQL y catálogo en MongoDB

Esta etapa añade el esquema, un migrador explícito y pruebas con MySQL real. **FastAPI todavía consulta MongoDB para usuarios.** No se ha creado un servicio Railway, copiado cuentas reales ni cambiado producción. La integración de los repositorios SQL con ambas APIs es una etapa posterior; cambiar solamente una URL no realiza esa integración.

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

## Copia explícita, pendiente de revisión

**No ejecutar sobre cuentas reales hasta completar la integración SQL y aprobar la copia y el cambio de producción.** Los siguientes comandos documentan el procedimiento; no se ejecutan al iniciar FastAPI.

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

Sin la configuración local, las pruebas que requieren MySQL se omiten: eso no equivale a verificar Railway. No se ejecutaron pruebas sobre una base Railway ni se migraron usuarios reales.

## Siguiente etapa

Implementar repositorios SQL para registro, autenticación, perfiles, permisos, preferencias, deseados, calificaciones, sesiones y auditoría; adaptar ambos contratos FastAPI sin cambiar sus consumidores. Resolver la combinación del catálogo MongoDB con promedios y recomendaciones SQL. Añadir vencimiento y limpieza de sesiones (MySQL no tiene el TTL de MongoDB). Ejecutar pruebas completas React → FastAPI → MySQL/MongoDB y verificar restauración de respaldos. Solo entonces revisar el cambio de producción con el usuario.
