# Estado de producción: 28 de noviembre de 2026

GameFinder está publicado en https://gamefinder-evaluacion.vercel.app, con FastAPI en https://gamefinder-api-uo0o.onrender.com. Las cuentas utilizan **MySQL en Railway**; juegos, tiendas, ofertas y precios permanecen en **MongoDB Atlas**.

## Actualización vigente del backend

El 28 de noviembre de 2026 se publicó `14d76e55cb79810225fbe66a7a401a8fcfa10689`
de `GameF1nder/gamefinder/main`, mediante el despliegue Render
`dep-dc5l4jcipgvc73cpd36g`, comprobado en estado **`live`**.
Se conservaron la configuración del servicio y sus conexiones. Los despliegues
automáticos continúan desactivados.

Verificaciones posteriores a esta actualización:

| Comprobación | Resultado observado |
|---|---|
| `/interfaz/health/db` | 200, MongoDB y MySQL conectados, `usuarios_store=mysql` |
| `/interfaz/health/usuarios` | 200, almacenamiento de cuentas MySQL conectado |
| `/interfaz/health/mysql-preparacion` | 200, `solo_lectura=false` |
| OpenAPI | Campos `imagenPortada`, `imagenFondo` e `imagenTarjeta` en `JuegoWrite` |
| Fuente externa de precios | Ruta retirada de OpenAPI; petición al endpoint anterior: 404 |
| Catálogo | 200, 20 juegos; juego de muestra con tres imágenes y precios simulados |
| Ofertas de Hollow Knight para PC/CLP | 200, nueve ofertas simuladas de esa selección |
| Lectura de reseñas | 200, respuesta de la API con el almacenamiento SQL activo |
| Perfil sin sesión | 401 |
| CORS del dominio público de Vercel | Origen permitido y preflight con credenciales correcto |
| Registros de aplicación de nivel error desde el inicio del despliegue | Ninguno devuelto por la consulta realizada |

Estas comprobaciones fueron de lectura; no se crearon usuarios, reseñas ni tiendas
de prueba en producción. No sustituyen un ensayo autenticado completo de los CRUD
para el video. Los siguientes apartados conservan el registro histórico de la
migración y de los despliegues anteriores.

Configuración activa del backend:

```dotenv
USERS_STORE=mysql
MIGRATION_READ_ONLY=false
```

## Copia realizada

El usuario ejecutó desde su PC el respaldo cifrado/verificado y `--aplicar-respaldo`. El importador reportó:

| Entidad | Filas |
|---|---:|
| Usuarios | 15 |
| Preferencias | 12 |
| Géneros de preferencias | 13 |
| Plataformas de preferencias | 4 |
| Asociaciones de géneros | 26 |
| Asociaciones de plataformas | 5 |
| Juegos guardados en deseados | 27 |
| Calificaciones | 31 |
| Sesiones y registros | 0 |

No se reportaron referencias a juegos ausentes. El importador comprobó cantidades dentro de su transacción y conservó identificadores y hashes bcrypt. Los documentos originales de cuentas en MongoDB se conservaron como origen histórico, pero la aplicación pública ya no los utiliza para esas operaciones. No existe sincronización entre las dos copias.

El respaldo `.gfbak` y su frase quedaron bajo control del usuario, fuera de Git. No se publicaron nombres, correos, hashes, credenciales ni el archivo de respaldo. Ese archivo corresponde al origen antes del cambio; no respalda automáticamente las nuevas escrituras de MySQL.

## Despliegues y verificaciones durante la migración

Durante la migración se desplegó el commit `be9f25010f1d3854db77dab9b2508bba83c484fe` de `GameF1nder/gamefinder/main`. Fue sustituido posteriormente por la actualización indicada al inicio de este documento.

- Pausa del origen: `dep-dc5jae0u01pc738vc7o0`, estado `live`. Se comprobaron 503 para escrituras en ambas APIs, CORS del frontend, catálogo disponible y un intervalo adicional de drenaje de 30 segundos antes de pedir el respaldo. El usuario confirmó que solo utilizaba el backend publicado.
- Activación SQL conservando la pausa: `dep-dc5jovs9v7es73arkas0`, estado `live`. Salud indicó MySQL y MongoDB conectados y motor de cuentas `mysql`.
- Reapertura de escrituras: `dep-dc5jpo56e07s73b1on60`, estado `live`.

Comprobaciones públicas posteriores a la reapertura:

| Comprobación | Resultado observado |
|---|---|
| `/interfaz/health/db` | 200, MongoDB y MySQL conectados, `usuarios_store=mysql` |
| `/interfaz/health/usuarios` | 200, `mysql` conectado |
| `/interfaz/health/mysql-preparacion` | 200, `solo_lectura=false` |
| Catálogo paginado | 200, 20 juegos y 31 calificaciones visibles |
| Perfil sin sesión | 401 |
| Login con dirección sintética inexistente | 401 y CORS permitido; no se creó una cuenta ni sesión |

No se realizó login automatizado con la contraseña de una persona real. El usuario confirmó posteriormente que podía utilizar la plataforma; esta confirmación no equivale a una verificación exhaustiva de todos los recorridos y permisos en producción. Las pruebas previas aisladas verificaron esos recorridos con cuentas sintéticas, incluyendo una cuenta recuperada con el migrador.

## Desarrollo local y seguimiento

En el `.env` local del backend usar `USERS_STORE=mysql` y `MIGRATION_READ_ONLY=false`, junto al `.env.mysql` privado y su CA. Mantener la configuración MongoDB para el catálogo. No arrancar otro backend que escriba cuentas en el origen MongoDB antiguo: produciría dos versiones distintas de los datos.

El código conserva el modo `mongo` para compatibilidad y pruebas; el archivo de ejemplo ahora indica el almacenamiento SQL vigente. Volver a MongoDB después de nuevas escrituras SQL necesita reconciliación, no solo cambiar una variable. No volver a ejecutar la importación sobre el destino activo: el importador rechaza sobrescribirlo.

Seguimiento pendiente: ensayo documentado de los flujos autenticados con cuentas de prueba, respaldo periódico de MySQL con prueba de restauración y revisión de permisos mínimos de la cuenta de aplicación frente a la cuenta de migración. Los despliegues automáticos de Render siguen desactivados. La copia cifrada y el origen conservado no sustituyen respaldos futuros del MySQL activo.
