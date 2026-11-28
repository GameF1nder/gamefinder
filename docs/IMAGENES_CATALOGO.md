# Imágenes de los videojuegos

Los 20 juegos actuales tienen una portada vertical (`imagenPortada`), una imagen
horizontal para tarjetas (`imagenTarjeta`) y un fondo panorámico (`imagenFondo`)
de la biblioteca/CDN de Steam. Las correspondencias de
título, App ID y URLs verificadas están en [el manifiesto](datos/portadas-juegos.json).
Se consultó la ficha de cada App ID para comprobar su título y se descargaron las
60 imágenes con respuesta HTTP 200 y tipo de contenido de imagen. No se consultaron
ni importaron precios, y no existe sincronización automática con Steam.

La ilustración corresponde al videojuego; usarla no atribuye una plataforma a
ninguna oferta. Algunos títulos de la fuente incluyen la edición comercial actual,
registrada en `tituloFuente`; el título del catálogo de GameFinder no se modifica.
Las imágenes y marcas pertenecen a sus respectivos titulares.

## Presentación

- Fondos: `library_hero.jpg`, 1920 × 620. No reutilizar el antiguo `header.jpg`
  de 460 píxeles para cubrir toda la pantalla: producía ampliación y pérdida de nitidez.
- Tarjetas: `capsule_616x353.jpg`, 616 × 353, en un marco horizontal estable.
- Ficha: `library_600x900_2x.jpg`, 600 × 900, en marco vertical 2:3.
- Las portadas y miniaturas usan `object-scale-down`, conservando proporciones.
  Las tarjetas encuadran su recurso horizontal con `object-cover` para llenar
  el marco 460:215; si falta ese recurso, la portada vertical se contiene completa.
  El fondo panorámico usa `object-cover` como ilustración decorativa de lado a lado.
- Perfil, reseñas, actividad y notificaciones: miniaturas completas, sin recortar.
- Se eliminó la ampliación de las imágenes al pasar el cursor y del fondo animado.
- Las proporciones se conservan; el espacio sobrante queda como margen del marco.

Las URLs se guardan en MongoDB. No requieren credenciales ni una nueva ruta de API.
Para futuros cambios, Administración permite editar las tres URLs por separado.
FastAPI valida los enlaces y conserva los campos omitidos; el adaptador React
distingue `imageUrl`, `cardImageUrl` y `backgroundUrl`. Un catálogo antiguo sin
`imagenTarjeta` usa la portada completa como reemplazo, sin recortarla.
Si el CDN cambia o deja de responder, permanece el recurso local de reemplazo;
los archivos originales no se copian a Git ni se presenta la fuente como alojamiento propio.

## Aplicación y comprobaciones

Se respaldaron los campos de imagen anteriores y el plan de cambios fuera de Git.
Solo se actualizan `imagenPortada`, `imagenTarjeta` e `imagenFondo`, con filtros por ID, título y URLs
previas para evitar sobrescribir ediciones simultáneas. No cambia ningún precio,
plataforma, usuario o reseña. La aplicación de estos datos es independiente del
despliegue del ajuste visual de React.

El frontend compiló y sus 88 pruebas pasaron. Pasaron además 18 pruebas de edición
de fichas y 13 recorridos React/HTTP con FastAPI y MongoDB emulado. Se verificó por
separado que la API publicada entrega las tres imágenes nuevas de los 20 juegos,
con precios y plataformas iguales a los anteriores.

La revisión en Chromium usa una copia de lectura del catálogo con las imágenes
descargadas, cuentas sintéticas y respuestas controladas; no escribe desde el navegador.
Se comprobaron inicio, catálogo, filtros, ofertas, ficha y reseñas, perfil,
preferencias, deseados, historial, notificaciones, administración, acceso, registro
y 404 a 320, 360, 390, 430, 768, 844 y 1440 píxeles. El caso 844 × 390 comprueba
orientación horizontal. No sustituye una prueba en teléfonos físicos o Safari.
La ejecución final completó 125 comprobaciones de pantalla sin desbordamientos
horizontales y decodificó correctamente los 60 recursos de imagen.

## Adaptación móvil

- Cabecera compacta y navegación inferior con etiquetas separadas.
- Tipografía de controles declarada en la capa base de CSS, para que respete las
  clases de tamaño de Tailwind. Los campos móviles mantienen 16 píxeles para evitar
  el zoom de enfoque por texto pequeño en iOS.
- Campos y selectores con anchura mínima flexible; encabezados largos y paginación
  se ajustan a varias líneas.
- Perfil adaptable a nombres largos, estadísticas y menú desplazable.
- Acceso y registro con altura limitada por `100dvh` y desplazamiento interno;
  las notificaciones también se ajustan al alto disponible.
- Márgenes de área segura, espacio reservado para navegación inferior y controles
  principales con altura táctil suficiente.

## Composición de la referencia de Figma Make

Referencia: [Buscador de juegos](https://www.figma.com/make/R6HEwVYDXvJ2UzdD18VPtl/Buscador-de-juegos).
Se conservaron las tres imágenes independientes de cada juego: tarjeta horizontal,
portada vertical y fondo sin texto. Hollow Knight utiliza las tres ilustraciones
que coinciden visualmente con las capturas compartidas por el usuario.
El fondo ocupa todo el encabezado con degradado oscuro para la lectura, mientras
la portada se mantiene completa a la izquierda en escritorio y centrada en móvil.
Cuando falta un fondo, la ficha conserva su degradado; no amplía la portada como
si fuera una ilustración panorámica.

La conexión Figma identificó el archivo y enumeró sus recursos, pero no permitió
leer el código de esos recursos. La captura y la sesión de archivo no están
soportadas por esas herramientas para archivos Make. La comparación visual se hizo
con las capturas proporcionadas, no con medidas internas extraídas del archivo.
No se garantiza una equivalencia píxel por píxel sin ese acceso al código/diseño.

Se verificaron las tarjetas y la ficha a 390 y 1440 píxeles en Chromium, sin
desbordamiento horizontal. La compilación y las 88 pruebas de frontend pasaron.
Esta revisión de composición no modifica MongoDB ni las funcionalidades de la API.

Los datos de Atlas ya están actualizados. La separación de imagen de tarjeta y los
ajustes móviles requieren publicar el frontend de esta rama. Para editar las
tres URLs desde Administración también debe desplegarse el backend actualizado.
