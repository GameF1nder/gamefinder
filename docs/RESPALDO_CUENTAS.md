# Respaldo cifrado y copia de las cuentas

## Alcance

El destino Railway ya fue preparado por el usuario y su auditoría reportó todas las tablas de datos vacías y una fila de control. La auditoría de MongoDB reportó 15 usuarios, 12 preferencias, 27 asociaciones de deseados y 31 calificaciones, sin referencias a juegos ausentes. Son observaciones del momento de esas ejecuciones; la copia final puede cambiar si continúan las escrituras.

Este procedimiento respalda los documentos de usuarios, preferencias/deseados embebidos, calificaciones, sesiones y registros administrativos. Incluye únicamente los identificadores de juegos para comprobar referencias. **No es un respaldo completo de MongoDB Atlas**: no incluye fichas, ofertas, tiendas ni índices. Conserva los documentos de origen y los hashes bcrypt; no recupera contraseñas ni borra colecciones.

El archivo `.gfbak` usa AES-256-GCM con autenticación, sal aleatoria de 16 bytes y nonce aleatorio de 12 bytes. La clave se deriva de una frase privada con Scrypt (`n=32768`, `r=8`, `p=1`, 32 bytes). El contenido BSON se representa en Extended JSON canónico dentro del cifrado para conservar identificadores, fechas y tipos. La cabecera y los parámetros del formato están versionados; los parámetros no se toman de un archivo arbitrario. El límite es de 256 MiB cifrados.

La frase se introduce con entrada oculta en una terminal interactiva, se confirma al crear la copia y debe tener al menos 16 caracteres. No se acepta por argumentos, variables de entorno ni tuberías que puedan mostrarla en registros o historial. Guardarla en un gestor de contraseñas o ubicación privada separada: sin ella no se puede abrir el archivo. No compartir frase, respaldo ni `.env` en el chat, GitHub o capturas. `*.gfbak` está excluido de Git y el ejemplo guarda el archivo fuera del repositorio.

## Preparar la ventana de copia

Antes de detener el servicio, completar y revisar la configuración SQL y TLS del backend público y tener preparada la versión de FastAPI compatible. Conservar `USERS_STORE=mongo` mientras se prepara el cambio. No crear usuarios de prueba en el destino definitivo: el importador exige tablas de datos vacías.

Al comenzar la ventana, detener las escrituras de cuentas en **todos** los backends conectados al origen, incluido el local y el público, y coordinar que los integrantes no escriban manualmente. Pausar solo el servidor local no detiene las escrituras del sitio publicado. Si se suspende el backend completo para conseguirlo, la página no podrá consultar su API durante esa pausa; preparar los pasos antes para reducir ese tiempo. No hace falta apagar MongoDB Atlas: el migrador necesita seguir leyéndolo.

Mantener la pausa desde el inicio del respaldo definitivo hasta finalizar la verificación y el cambio de almacenamiento. La lectura de varias colecciones no es una instantánea transaccional global. Importar el mismo respaldo evita leer un segundo conjunto distinto, pero no vuelve coherente una copia que se tomó mientras había escrituras.

## Crear y comprobar el archivo

En la **terminal del BACKEND**, raíz del repositorio, después de actualizar `main` e instalar `requirements-migracion-mysql.lock.txt`:

```powershell
$respaldoGameFinder = Join-Path $env:USERPROFILE ("GameFinderRespaldos\usuarios-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".gfbak")
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --respaldar "$respaldoGameFinder"
```

La carpeta se crea automáticamente. Se pide la frase dos veces y se verifica el descifrado después de escribir y sincronizar el archivo. Un archivo existente no se sobrescribe. La salida `respaldado_y_verificado` muestra conteos y SHA-256 del archivo cifrado; no muestra nombres, correos, hashes de contraseñas, URI ni frase privada. El SHA identifica el archivo, pero no reemplaza la verificación autenticada ni la frase.

Se puede comprobar nuevamente sin conexión a ninguna base:

```powershell
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --verificar-respaldo "$respaldoGameFinder"
```

La salida esperada es `respaldo_verificado`, con los mismos conteos. Una frase incorrecta, un archivo alterado o truncado impiden la recuperación. Si se interrumpe la creación, no dar la copia por válida sin verificarla; conservar el origen y crear otro archivo con nombre diferente.

## Importar la copia revisada

Con escrituras aún pausadas, revisar los conteos y auditar de nuevo el destino:

```powershell
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --auditar-destino
```

Solo si sigue preparado y vacío, importar el archivo verificado:

```powershell
.\.venv-interfaz\Scripts\python.exe -m scripts.migrar_usuarios_mysql --aplicar-respaldo "$respaldoGameFinder"
```

El comando pide la frase de forma oculta, descifra y valida antes de conectar a SQL y luego usa el importador transaccional existente. No vuelve a consultar MongoDB ni utiliza las conexiones del origen durante esta operación. La salida correcta es `aplicado_desde_respaldo`. Un error revierte sus inserciones; una importación completada no puede repetirse para sobrescribir datos. No mezclar cuentas creadas directamente en MySQL con la copia: ante un destino ocupado se requiere reconciliación explícita.

Comprobar después los conteos de `--auditar-destino`, salud del backend y acceso de cuentas migradas con `USERS_STORE=mysql` en el contexto controlado del cambio. Habilitar escrituras públicas solo cuando la copia y la nueva configuración hayan sido verificadas. Mantener el origen MongoDB y el respaldo; no eliminar datos como parte de este procedimiento. Volver a MongoDB tras aceptar nuevas escrituras SQL requiere reconciliarlas.

## Recuperación y pruebas realizadas

La recuperación se comprueba descifrando el archivo y aplicándolo en una base **nueva, vacía y preparada**, nunca sobre una base activa con datos. Se puede usar `--crear-esquema` para preparar un destino nuevo o el preparador específico si contiene las cinco tablas Railway compatibles. El archivo no crea por sí mismo un servicio Railway ni configura usuarios/permisos del servidor.

Se ejecutaron 47 pruebas correctas y una omitida en las suites de respaldo, migración y adaptación, con datos sintéticos y MySQL real local. La recuperación real verificó ID, hash bcrypt válido, deseados y calificaciones, y rechazó repetir la copia aplicada. Las otras pruebas verificaron alteración, frase incorrecta, archivos ajenos/truncados, no sobrescritura, no exposición en la salida y operación offline sin nuevas lecturas MongoDB. No se respaldaron ni copiaron cuentas reales en esta implementación. El caso omitido necesita la configuración TLS local adicional y ya había sido verificado en la integración anterior.
