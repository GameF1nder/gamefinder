# GameFinder

La separación de usuarios en MySQL y catálogo en MongoDB Atlas ya tiene esquema, migrador y repositorios FastAPI opcionales. `USERS_STORE=mongo` conserva el comportamiento actual; la activación MySQL en producción y la copia de cuentas siguen pendientes. Consulta [integración, configuración y pruebas de ambas APIs](docs/USUARIOS_MYSQL_FASTAPI.md) y [el procedimiento de migración](docs/MIGRACION_MYSQL.md).

GameFinder está disponible en https://gamefinder-evaluacion.vercel.app, con FastAPI en **Render** y MongoDB Atlas. Consulta [despliegue, variables y comprobaciones](docs/DESPLIEGUE_RENDER_VERCEL.md) para conocer la configuración y las verificaciones pendientes.

La ficha permite consultar precios reales de PC mediante CheapShark, cuya moneda original es USD. El selector de la página permite visualizar precios en CLP, EUR y USD con [conversión de referencia](docs/MONEDAS.md). Consulta [cobertura, uso y pruebas de la fuente](docs/PRECIOS_REALES.md).

GameFinder es una plataforma web de búsqueda, comparación de precios y recomendación personalizada de videojuegos. Esta aplicación centraliza en una sola vista la ficha de cada juego y sus precios vigentes en múltiples tiendas digitales asociadas, resolviendo la dispersión de información en el mercado.  

## Características principales

* **Comparación de precios centralizada:** El sistema muestra los precios vigentes en tiendas como Steam, Epic Games Store, PlayStation Store, Xbox Store y Nintendo eShop. Los precios de estas fuentes externas se actualizan mediante un proceso automatizado al menos una vez al día.
* **Búsqueda estructurada:** El sistema permite a cualquier usuario buscar juegos por nombre, así como aplicar filtros por género y plataforma.
* **Motor de recomendaciones:** Genera recomendaciones personalizadas de juegos calculando un puntaje de afinidad. Este cálculo se alimenta del historial de calificaciones del usuario y de sus preferencias explícitas, las cuales incluyen géneros favoritos, plataformas disponibles y rango de precio.
* **Sistema de comunidad y reseñas:** Los usuarios registrados pueden otorgar una calificación de 1 a 5 estrellas y redactar una reseña. La plataforma concentra estas evaluaciones para mostrar una calificación promedio de cada juego. Los usuarios también pueden editar o eliminar sus propias calificaciones.
* **Lista de deseados (Wishlist) y notificaciones:** Los usuarios pueden agregar y quitar juegos de una lista de deseados. El sistema notifica de forma automática al usuario cuando existe una baja de precio en alguno de los juegos guardados en esta lista.
* **Panel de administración:** Incluye herramientas para que un administrador pueda crear, editar, deshabilitar y eliminar juegos del catálogo. Además, permite gestionar las tiendas, actualizar precios manualmente y moderar, ocultar o eliminar reseñas que infrinjan las normas de la comunidad.

## Arquitectura y Diseño

* **Rendimiento:** El sistema asegura tiempos de respuesta menores a 1 segundo para búsquedas y detalles de juegos bajo condiciones normales, optimizado gracias a un backend con soporte **100% asíncrono**.
* **Mantenibilidad:** El código del proyecto se organiza por dominios (enrutadores, modelos y bases de datos) para facilitar su evolución. Se eliminaron dependencias monolíticas centralizadas a favor de un diseño modular.
* **Persistencia de Datos (NoSQL):** La base de datos adopta un enfoque orientado a documentos. Para evitar operaciones costosas de cruce de datos (JOINs) y maximizar la velocidad de lectura, atributos complejos como la `lista_deseados` y las `tiendas` se guardan como sub-documentos embebidos.
* **Compatibilidad:** La interfaz es completamente *responsive*, asegurando un correcto funcionamiento en escritorio, tablet y móvil a través de navegadores modernos como Chrome, Firefox y Edge.
* **Seguridad:** Las contraseñas se almacenan utilizando un algoritmo de hash con salt (ej. bcrypt) y las comunicaciones viajan cifradas mediante HTTPS.

## Tecnologías Utilizadas

* **Backend:** Python, FastAPI, Pydantic v2 (para validación y serialización BSON/ObjectId).
* **Base de Datos:** MongoDB con Motor para el catálogo; MySQL con PyMySQL como opción de cuentas mediante `USERS_STORE=mysql`, pendiente de activación en producción.
* **Infraestructura:** MongoDB Atlas, backend FastAPI en Render y frontend React/Vite en Vercel.
* **Control de Versiones:** Git y GitHub.

## Estructura del Backend

El backend ha sido refactorizado, moviendo la lógica de consultas de un archivo global hacia módulos específicos por entidad:
* `main.py`: Punto de entrada de la aplicación y registro de rutas principales, posicionado en la raíz del proyecto.
* `app/models.py`: Modelos de datos estructurados para traducción fluida entre objetos de base de datos (BSON) y respuestas web (JSON).
* `app/routers/juegos.py`: Centraliza las operaciones del catálogo, motor de búsqueda y la gestión de reseñas de la comunidad asociadas al juego.
* `app/routers/usuarios.py`: Gestiona las cuentas de usuario, el inicio de sesión (Login) y las actualizaciones atómicas para agregar o quitar juegos de la Wishlist.

## Instalación y Ejecución Local

1. Clonar el repositorio:
   ```bash
   git clone https://github.com/GameF1nder/gamefinder.git
   cd gamefinder

   ```


## Frontend integrado en una rama de trabajo

La rama `funcionalidad/integracion-frontend` añade el frontend existente de GameFinder en `frontend/`, conservando su diseño, componentes y recursos. El backend del equipo permanece en la raíz. La integración inicial conservó sus archivos; la revisión posterior corrige sus permisos sin sustituir su arquitectura ni modificar `requirements.txt`.

Para conectar todas las funciones del frontend se incorpora una entrada opcional `main_interfaz:app`, con el contrato compatible en `/interfaz` y el mismo cliente MongoDB del equipo. Consulta [instalación, origen y verificaciones](docs/INTEGRACION_FRONTEND.md). No se despliega ni se modifica Atlas al incorporar estos archivos.


## Permisos del backend: paso 1

Las rutas originales ahora verifican titularidad de cuentas/reseñas y reservan las escrituras de catálogo, ofertas y tiendas a administradores. Ambas APIs utilizan sesiones revocables: cerrar sesión impide reutilizar el token en cualquiera de ellas. Los tokens antiguos sin `jti` requieren iniciar sesión nuevamente.

Consulta [política, compatibilidad, pruebas y límites](docs/SEGURIDAD_BACKEND.md). Esta etapa añade 45 pruebas aisladas y no modifica Atlas ni publica la aplicación. La verificación posterior con una base Atlas separada de pruebas está documentada en el paso 2. La descripción inicial del proyecto expresa sus objetivos; el alcance realmente implementado y verificado se detalla en [la documentación de integración](docs/INTEGRACION_FRONTEND.md).


## Verificación de MongoDB y Atlas: paso 2

Se añadieron un diagnóstico sin escrituras y un ejecutor de pruebas con una base vacía exclusiva, configurada mediante `.env.pruebas`. La suite se verificó con MongoDB 8.0.4 real local: 154 pruebas de backend y 10 recorridos HTTP aprobados. El usuario de Atlas `gamefinder_pruebas_user` ya está creado con `readWrite` solo sobre `gamefinder_pruebas`. El paso 2 automatizado quedó completado desde Windows: 154 pruebas de backend y diez recorridos del frontend aprobados contra Atlas, en dos ejecuciones, con limpieza terminada. Se utilizaron datos sintéticos en `gamefinder_pruebas`; no se modificaron los datos de la base actual. Consulta [preparación de Atlas y comandos para VS Code](docs/PRUEBAS_MONGODB_ATLAS.md). El estado posterior de publicación se documenta a continuación.

## Backend público en Render

Desde el 26 de noviembre de 2026, la API está disponible en https://gamefinder-api-uo0o.onrender.com, con [Swagger del contrato del frontend](https://gamefinder-api-uo0o.onrender.com/interfaz/docs). Se verificaron su estado `live`, la conexión con Atlas, la lectura del catálogo y la respuesta 401 del perfil sin sesión. No se modificaron documentos de la base actual. La conexión del frontend en Vercel y sus sesiones públicas siguen pendientes; consulta el [registro del despliegue y los pasos restantes](docs/DESPLIEGUE_RENDER_VERCEL.md).
