# Consulta de precios reales de PC

La ficha utiliza un selector de plataformas. Al pulsar **PC**, FastAPI consulta CheapShark bajo demanda y el comparador muestra las ofertas que esa fuente devuelve. Al seleccionar otra plataforma, se muestran sus ofertas y las tiendas relacionadas mediante el campo `plataformas` de MongoDB.

La integración utiliza la [API pública de CheapShark](https://apidocs.cheapshark.com/). Su documentación permite el uso sin clave y exige utilizar sus enlaces de redirección para enviar compradores a las ofertas. Las solicitudes identifican a GameFinder mediante `User-Agent`.

## Cobertura y monedas

CheapShark informa precios de juegos digitales de PC en USD. Las ofertas de esta consulta llevan plataforma PC y moneda USD. El comparador conserva las ofertas guardadas que tengan una plataforma explícita. En PC se combinan con las ofertas de la fuente, dando prioridad a la fuente cuando coinciden tienda y moneda. La fuente informa USD y la página permite visualizar los importes en CLP, EUR o USD mediante tasas de referencia. La elección inicial de la página es CLP y se conserva al cambiar de plataforma. Consulta [monedas y conversiones](MONEDAS.md). Las consultas de esta fuente quedan fuera de las comparaciones de consola y de los precios regionales en CLP.

El registro de una tienda en MongoDB no garantiza que CheapShark la cubra ni que exista una oferta para ese juego. Las ofertas de la fuente que tengan tiendas inactivas o precios inválidos quedan fuera del resultado. Las tiendas de MongoDB relacionadas con la plataforma seleccionada aparecen con «Sin precio registrado» si falta una oferta para esa moneda. Su enlace lleva a la página de la tienda y la disponibilidad del juego queda por confirmar. La disponibilidad regional y la edición deben confirmarse en la tienda. Los enlaces de ejemplo y precios guardados anteriormente requieren su propia revisión.

## Identificación del juego

La búsqueda parte del título guardado del juego. Una coincidencia exacta única permite consultar sus ofertas. Si aparecen varias coincidencias, el usuario elige. Cuando la búsqueda exacta queda vacía, se ofrecen las coincidencias parciales y se exige elegir la edición, incluso si aparece una sola. La API valida que el identificador elegido pertenezca a los candidatos de esa búsqueda.

La selección se utiliza en la consulta de la ficha. Las consultas de precios son de lectura y conservan los documentos actuales. La configuración inicial de tiendas se describe a continuación.

## Relación de tiendas y plataformas

El contrato utiliza el array opcional `plataformas` en cada tienda. Es el mismo campo que administra el editor de tiendas y que valida las ofertas del backend. Los nombres coinciden con los utilizados en los juegos. Un campo ausente o nulo indica que la tienda está sin configurar.

Con autorización del usuario se añadió únicamente ese campo a 11 tiendas de la base `GameFinder`. Se guardó un respaldo previo y se verificó que los demás campos de esos documentos conservaran sus valores. Las actualizaciones se limitaron a los identificadores revisados y exigieron que el campo siguiera ausente, con `upsert=false`.

| Tiendas | Plataformas iniciales |
| --- | --- |
| Steam, Epic Games Store, GOG, Humble Store, Fanatical, Green Man Gaming, Ubisoft Store | PC |
| PlayStation Store | PlayStation 4, PlayStation 5 |
| Microsoft Store | PC, Xbox One, Xbox Series X/S |
| Nintendo eShop | Nintendo Switch |
| eneba | PC, PlayStation 4, PlayStation 5, Xbox One, Xbox Series X/S, Nintendo Switch |

Xbox 360 queda pendiente de verificar para cada tienda. La asignación inicial utiliza las plataformas actuales indicadas arriba. Los administradores pueden modificar la relación desde el editor de tiendas. El backend comprueba las incompatibilidades con ofertas clasificadas existentes antes de restringir plataformas.

Las comprobaciones públicas de `GET /api/tiendas?plataforma=...` devolvieron nueve tiendas para PC, PlayStation Store y eneba para PlayStation 5, Microsoft Store y eneba para Xbox One, y Nintendo eShop y eneba para Nintendo Switch.

La relación indica qué plataformas maneja una tienda. Cada precio conserva su propia `plataforma` para identificar la versión del juego. Las ofertas antiguas con plataforma desconocida siguen accesibles en «Sin plataforma informada».

El respaldo de las tiendas previo a esta operación se guardó como archivo separado. Una restauración debe limitarse al campo `plataformas` y a los identificadores del respaldo, comprobando primero si hubo ediciones posteriores. Evitar reemplazar documentos completos permite conservar cambios realizados después de la configuración inicial.

## Endpoint

`GET /interfaz/juegos/{id_juego}/precios-reales`

El navegador utiliza `/api/juegos/{id_juego}/precios-reales` mediante el proxy de Vercel. El parámetro opcional `proveedor_id` permite confirmar una edición. La respuesta incluye fuente, moneda, plataforma, candidatos, edición consultada y ofertas. Los identificadores de tiendas externas usan el prefijo `cheapshark:` y sus nombres provienen de esa fuente.

La consulta limita a 20 solicitudes por minuto según la política de IP de la aplicación. Utiliza una caché de memoria de cinco minutos, con hasta 128 consultas por proceso. Los errores y límites del proveedor se comunican al usuario y permiten reintentar. El plazo del navegador para esta operación es de 40 segundos y cada conexión a la fuente admite hasta ocho segundos.

`consultadoEn` describe el momento de la consulta en GameFinder. Las respuestas pueden utilizar la caché indicada. La fuente de este endpoint no informa una fecha de actualización individual para cada precio y la integración deja ese atributo fuera de las ofertas.

## Publicación y pruebas

La fuente de precios ya está publicada en Render. La nueva navegación por plataforma requiere publicar el frontend actualizado en Vercel. La integración utiliza HTTPS y la API pública, sin variables ni credenciales adicionales. El backend debe poder conectarse a `www.cheapshark.com`.

Las regresiones están en `pruebas_interfaz/test_precios_reales.py` y `frontend/tests/live-prices.test.tsx`. Usan respuestas sintéticas controladas, verifican monedas, plataformas, selección de edición, errores, caché y ausencia de escrituras en los juegos.

Se ejecutaron 163 pruebas de backend aprobadas, con tres pruebas de MongoDB real aislado omitidas, 86 pruebas de frontend aprobadas, 13 recorridos React/HTTP aprobados y la compilación de producción aprobada. Una consulta HTTP ASGI al endpoint con un juego sintético en memoria y la API real devolvió HTTP 200 con ofertas de GOG y Steam para Cyberpunk 2077. El documento del juego permaneció igual después de esa consulta.

Se ejecutaron consultas reales a la API para Celeste, Hades y Cyberpunk 2077 durante el desarrollo. Cyberpunk 2077 devolvió ofertas de Steam y GOG. La búsqueda exacta de The Witcher 3 Wild Hunt quedó vacía en esa comprobación. Los precios y la cobertura pueden cambiar.

El catálogo, sus filtros por precio y los avisos de deseados continúan utilizando los precios guardados en MongoDB. La integración inicial consulta precios reales al solicitarlo desde la ficha. Extender la actualización a esas funciones requiere definir sincronización, correspondencias de ediciones, regiones y condiciones de uso de cada fuente.

## Verificación del selector de plataformas

La revisión del selector aprobó 89 pruebas de frontend, 13 recorridos React/HTTP y la compilación de producción. Las 163 pruebas de backend aprobaron, con tres pruebas que requieren MongoDB real aislado omitidas. El servidor HTTP de pruebas utiliza un proveedor sintético para aislar la fuente externa.

Una comprobación de Chromium con la interfaz local y respuestas de la API pública abrió Celeste, pulsó PC y recibió la oferta de Steam en USD. Al cambiar a PlayStation 4 aparecieron PlayStation Store y eneba con precio pendiente, sin las ofertas de Steam. La vista de 390 píxeles quedó sin desbordamiento horizontal y el recorrido terminó sin errores JavaScript. Para esa comprobación se utilizó un puente de lectura a la API pública porque el proxy HTTPS del entorno local rechazó las conexiones directas desde Vite.
