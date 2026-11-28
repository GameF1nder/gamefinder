# Imágenes de los videojuegos

Los 20 juegos actuales tienen una portada vertical (`imagenPortada`) y una imagen
horizontal (`imagenFondo`) de la biblioteca/CDN de Steam. Las correspondencias de
título, App ID y URLs verificadas están en [el manifiesto](datos/portadas-juegos.json).
Se consultó la ficha de cada App ID para comprobar su título y se descargaron las
40 imágenes con respuesta HTTP 200 y tipo de contenido de imagen. No se consultaron
ni importaron precios, y no existe sincronización automática con Steam.

La ilustración corresponde al videojuego; usarla no atribuye una plataforma a
ninguna oferta. Algunos títulos de la fuente incluyen la edición comercial actual,
registrada en `tituloFuente`; el título del catálogo de GameFinder no se modifica.
Las imágenes y marcas pertenecen a sus respectivos titulares.

## Presentación

- Tarjetas: imagen horizontal en marco estable 460:215, centrada y con `object-contain`.
- Ficha: portada vertical en marco 2:3 con `object-contain`.
- Perfil, reseñas, actividad y notificaciones: miniaturas completas, sin recortar.
- Se eliminó la ampliación de las imágenes al pasar el cursor y del fondo animado.
- Las proporciones se conservan; el espacio sobrante queda como margen del marco.

Las URLs se guardan en MongoDB. No requieren credenciales ni una nueva ruta de API.
Para futuros cambios, Administración permite editar las imágenes de cada ficha.
Si el CDN cambia o deja de responder, permanece el recurso local de reemplazo;
los archivos originales no se copian a Git ni se presenta la fuente como alojamiento propio.

## Aplicación y comprobaciones

Se respaldaron los campos de imagen anteriores y el plan de cambios fuera de Git.
Solo se actualizan `imagenPortada` e `imagenFondo`, con filtros por ID, título y URLs
previas para evitar sobrescribir ediciones simultáneas. No cambia ningún precio,
plataforma, usuario o reseña. La aplicación de estos datos es independiente del
despliegue del ajuste visual de React.

El frontend compiló y sus 87 pruebas pasaron. Se comprobó inicio y ficha en Chromium
a 1440 y 390 píxeles de ancho usando una copia de lectura del catálogo con las
imágenes preparadas, sin escribir desde el navegador. Las tarjetas muestran las
imágenes completas y no se detectó desbordamiento horizontal. Esto verifica esos
dos tamaños de navegador, no todos los dispositivos físicos.
