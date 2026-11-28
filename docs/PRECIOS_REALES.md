# Consulta de precios reales de PC

La ficha incluye el botón **Consultar precios reales de PC**. FastAPI consulta CheapShark bajo demanda y el comparador muestra las ofertas que esa fuente devuelve, ordenadas por precio. La fuente puede ofrecer varias tiendas para un título y una sola para otro.

La integración utiliza la [API pública de CheapShark](https://apidocs.cheapshark.com/). Su documentación permite el uso sin clave y exige utilizar sus enlaces de redirección para enviar compradores a las ofertas. Las solicitudes identifican a GameFinder mediante `User-Agent`.

## Cobertura y monedas

CheapShark informa precios de juegos digitales de PC en USD. Las ofertas de esta consulta llevan plataforma PC y moneda USD. El comparador conserva los precios guardados en una sección desplegable independiente. Las consultas de esta fuente quedan fuera de las comparaciones de consola y de los precios regionales en CLP.

El registro de una tienda en MongoDB no garantiza que CheapShark la cubra ni que exista una oferta para ese juego. Las tiendas sin ofertas, inactivas o con precios inválidos quedan fuera del resultado. La disponibilidad regional y la edición deben confirmarse en la tienda. Los enlaces de ejemplo y precios guardados anteriormente requieren su propia revisión.

## Identificación del juego

La búsqueda parte del título guardado del juego. Una coincidencia exacta única permite consultar sus ofertas. Si aparecen varias coincidencias, el usuario elige. Cuando la búsqueda exacta queda vacía, se ofrecen las coincidencias parciales y se exige elegir la edición, incluso si aparece una sola. La API valida que el identificador elegido pertenezca a los candidatos de esa búsqueda.

La selección se utiliza en la consulta de la ficha. MongoDB conserva sus documentos actuales. La integración no modifica juegos, tiendas, precios ni plataformas, ni realiza barridos automáticos del catálogo.

## Endpoint

`GET /interfaz/juegos/{id_juego}/precios-reales`

El navegador utiliza `/api/juegos/{id_juego}/precios-reales` mediante el proxy de Vercel. El parámetro opcional `proveedor_id` permite confirmar una edición. La respuesta incluye fuente, moneda, plataforma, candidatos, edición consultada y ofertas. Los identificadores de tiendas externas usan el prefijo `cheapshark:` y sus nombres provienen de esa fuente.

La consulta limita a 20 solicitudes por minuto según la política de IP de la aplicación. Utiliza una caché de memoria de cinco minutos, con hasta 128 consultas por proceso. Los errores y límites del proveedor se comunican al usuario y permiten reintentar. El plazo del navegador para esta operación es de 40 segundos y cada conexión a la fuente admite hasta ocho segundos.

`consultadoEn` describe el momento de la consulta en GameFinder. Las respuestas pueden utilizar la caché indicada. La fuente de este endpoint no informa una fecha de actualización individual para cada precio y la integración deja ese atributo fuera de las ofertas.

## Publicación y pruebas

Se requiere publicar esta versión del backend en Render y del frontend en Vercel para habilitar el recorrido completo. La integración utiliza HTTPS y la API pública, sin variables ni credenciales adicionales. El backend debe poder conectarse a `www.cheapshark.com`.

Las regresiones están en `pruebas_interfaz/test_precios_reales.py` y `frontend/tests/live-prices.test.tsx`. Usan respuestas sintéticas controladas, verifican monedas, plataformas, selección de edición, errores, caché y ausencia de escrituras en los juegos.

Se ejecutaron 163 pruebas de backend aprobadas, con tres pruebas de MongoDB real aislado omitidas, 86 pruebas de frontend aprobadas, 13 recorridos React/HTTP aprobados y la compilación de producción aprobada. Una consulta HTTP ASGI al endpoint con un juego sintético en memoria y la API real devolvió HTTP 200 con ofertas de GOG y Steam para Cyberpunk 2077. El documento del juego permaneció igual después de esa consulta.

Se ejecutaron consultas reales a la API para Celeste, Hades y Cyberpunk 2077 durante el desarrollo. Cyberpunk 2077 devolvió ofertas de Steam y GOG. La búsqueda exacta de The Witcher 3 Wild Hunt quedó vacía en esa comprobación. Los precios y la cobertura pueden cambiar.

El catálogo, sus filtros por precio y los avisos de deseados continúan utilizando los precios guardados en MongoDB. La integración inicial consulta precios reales al solicitarlo desde la ficha. Extender la actualización a esas funciones requiere definir sincronización, correspondencias de ediciones, regiones y condiciones de uso de cada fuente.
