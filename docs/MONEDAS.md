# Moneda de visualización

El cliente puede elegir CLP, EUR o USD desde la barra superior y desde el comparador. Ambos controles comparten la elección. CLP es el valor inicial y la preferencia se guarda en el navegador mediante `gamefinder.moneda`. Cambiar de plataforma conserva esa elección.

La preferencia se aplica a los precios del inicio, tarjetas, ficha, comparador, deseados y avisos de precios. Los importes convertidos llevan «≈». Si una tasa falta, el importe permanece en su moneda original y se comunica la indisponibilidad de la conversión.

## Fuente y cálculo

FastAPI consulta la [API de Frankfurter](https://frankfurter.dev/es/) mediante `/v2/rates?base=USD&quotes=CLP,EUR`. La fuente agrega tasas de referencia de instituciones oficiales. Estas tasas pueden diferir del cambio que aplica una tienda o un medio de pago. La página muestra la fuente y las fechas de referencia. El comparador también muestra el importe original y la tasa utilizada en cada conversión.

Las tasas se normalizan con base USD. La conversión utiliza `importe / tasa_origen * tasa_destino`. La comparación y el ordenamiento usan el valor antes de redondearlo para su presentación. CLP se presenta sin decimales, EUR y USD con dos. Los precios confirmados de cero se conservan.

El precio de cobro y su moneda original siguen siendo los informados por la tienda. La conversión de un precio de PC en USD a CLP representa una estimación de cambio. Los precios regionales y las condiciones de compra se consultan en la tienda.

## API y disponibilidad

`GET /interfaz/monedas/tasas`, disponible en el frontend como `/api/monedas/tasas`, devuelve `base`, `tasas`, `fechas`, `fuente` y `urlFuente`. La operación es pública y de lectura. Frankfurter se consulta por HTTPS y permite el uso sin clave.

El backend mantiene una caché en memoria de una hora y agrupa las solicitudes concurrentes de actualización. Exige tasas positivas y finitas y fechas que estén entre hoy y los siete días anteriores. Un fallo se comunica con HTTP 503 y suspende nuevos intentos contra la fuente durante un minuto. La caché vencida queda fuera de las respuestas de éxito.

El navegador actualiza las tasas una vez por hora mientras la página está abierta y permite reintentar después de un fallo. Los precios en monedas que no estén cubiertas conservan su importe original. Si falta una tasa para alguna oferta, el comparador evita declarar un mínimo entre importes incomparables.

## Datos y configuración

La preferencia de visualización conserva los precios y monedas guardados en MongoDB. Las notificaciones siguen comprobando bajadas en la moneda original, por lo que un cambio de divisa de visualización no genera una bajada ficticia. Los presupuestos, filtros numéricos en CLP y los formularios de administración mantienen sus unidades de registro explícitas.

Las tarjetas y filtros actuales parten del catálogo guardado en MongoDB. Convertir el importe mostrado conserva esa fuente del precio. Los importes de videojuegos son simulados y provienen únicamente de MongoDB; la fuente externa de tasas solo convierte monedas.

Publicar esta función requiere desplegar el endpoint nuevo en Render y el frontend en Vercel. El backend necesita acceso de salida a `api.frankfurter.dev`. No requiere credenciales ni variables nuevas. La política CSP del frontend conserva las conexiones al mismo origen mediante `/api`.

## Pruebas

`pruebas_interfaz/test_monedas.py` cubre la ruta HTTP, caché, rechazo de tasas inválidas, fechas antiguas o futuras, fallos de la fuente y ausencia de escrituras en los juegos. `frontend/tests/currency.test.tsx` cubre conversiones directas e inversas, precisión, importes inválidos, preferencia compartida y persistencia, y recuperación después de un fallo.

Las pruebas del comparador verifican cambios de moneda sin cambiar la plataforma y la elección global se comprueba mediante React, HTTP y FastAPI con tasas sintéticas controladas.

En esta revisión aprobaron 172 pruebas de backend, con tres pruebas de MongoDB real aislado omitidas, 93 pruebas de frontend, 13 recorridos React/HTTP y la compilación de producción. Una petición HTTP ASGI al endpoint nuevo consultó la fuente real y devolvió HTTP 200 con tasas para CLP y EUR.

La comprobación de Chromium utilizó la interfaz local, las respuestas de la API pública para el catálogo y precios, y la respuesta real del endpoint de tasas previamente verificada. Mostró Celeste en CLP, EUR y USD, mantuvo la moneda al seleccionar PlayStation 4 y conservó la preferencia después de recargar. La vista de 390 píxeles quedó sin desbordamiento horizontal y el recorrido terminó sin errores JavaScript.
