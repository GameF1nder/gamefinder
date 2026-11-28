# Precios simulados por tienda y plataforma

GameFinder usa únicamente los precios guardados en `juegos.precios` en MongoDB.
No descarga cotizaciones de videojuegos. Los importes son ilustrativos: no
demuestran que una tienda venda ese título ni que tenga ese precio o stock.
La ficha, las tarjetas y el pie de página identifican la simulación.
Los enlaces del comparador abren la página general de la tienda.

Cada oferta tiene `ofertaId`, `tiendaId` (ObjectId), `plataforma`, `precio`,
`moneda`, `fechaActualizacion`, `simulado: true` y `fuente`. Los nuevos precios
administrativos se etiquetan como `simulacion-manual` desde FastAPI.
Una combinación tienda/plataforma/moneda admite un solo precio por juego.
La fecha indica registro o generación, nunca verificación en la tienda.

## Generación inicial

`integracion_frontend/services/precios_simulados.py` genera ofertas deterministas:

- Base CLP: mínimo válido del catálogo anterior. No representa una cotización.
- Factor por tienda y plataforma derivado de SHA-256: Eneba entre 0,80 y 1,00;
  otras tiendas entre 0,95 y 1,15. Consolas multiplican por 1,15.
- Valores positivos redondeados a centenas más 90, mínimo 990 CLP; gratis sigue en 0.
- Solo plataformas registradas en cada videojuego. Steam solo PC; Eneba todas
  las del juego. Las demás usan la intersección juego/tienda.
- No inventa descuentos, precios originales ni enlaces de producto.
- ID estable y base original en `simulacionPrecios`: repetir no acumula descuentos.

Los precios buscan magnitudes plausibles para una demostración, sin afirmar
exactitud comercial. Las tiendas y videojuegos existentes conservan sus IDs.
Eneba registra la unión de plataformas actuales del catálogo, incluida Xbox 360;
al incorporar plataformas futuras deben actualizarse sus plataformas desde Administración.

## Plan, copia y recuperación

Antes de aplicar cambios, exportar `_id`, `titulo`, `plataformas`, `precios`,
`precio_mas_barato` y `simulacionPrecios` de juegos y los documentos de tiendas.
Conservar estas copias fuera de Git. Desde la **terminal BACKEND (raíz)**:

```powershell
.\.venv-interfaz\Scripts\python.exe -m scripts.planificar_precios_simulados --juegos juegos-antes.json --tiendas tiendas-antes.json --salida plan-simulacion.json
```

Acepta arrays Extended JSON. Solo produce un archivo, sin conectarse a MongoDB.
Revisar el plan antes de aplicarlo. Cada filtro comprueba `_id`, plataformas y
precios anteriores; exigir `matchedCount == 1`. Si cambian datos concurrentemente,
detener y volver a auditar; nunca reemplazar el documento completo.

Para recuperar, restaurar únicamente los campos modificados desde la copia,
comprobando primero que coincidan con la versión aplicada; si no existía
`simulacionPrecios`, retirarlo. No afecta cuentas MySQL, reseñas ni listas de deseos.

## Monedas y avisos

La generación almacena CLP. El usuario puede seleccionar CLP, USD o EUR mediante
la [conversión de referencia](MONEDAS.md). La API de tasas cambia monedas y no
obtiene precios de juegos. Una conversión fallida conserva la moneda original.
Los avisos de bajadas comparan precios almacenados y corresponden a la simulación.

## Verificación

`pruebas_interfaz/test_precios_simulados.py` comprueba separación de plataformas,
precios acotados, IDs únicos, repetibilidad, plan sin escrituras y etiquetas en
las operaciones administrativas. `frontend/tests/simulated-prices.test.tsx`
comprueba los cambios de plataforma, monedas y ausencia de consultas de precios externas.

### Aplicación y verificaciones del 28 de noviembre de 2026

Se actualizaron los precios de los 20 juegos existentes: 219 ofertas CLP simuladas,
entre 3.390 y 49.790 CLP. Steam conserva PC; Eneba incluye las siete plataformas
actuales del catálogo. No se crearon juegos ni tiendas, ni se modificaron cuentas,
reseñas o listas de deseos. Se conservaron copias Extended JSON y un plan con
condiciones de concurrencia fuera del repositorio. Los 22 filtros (20 juegos y
dos tiendas) coincidieron con un único documento; Steam no necesitó cambios.
La lectura posterior desde Atlas coincidió con el plan y la API publicada devolvió
los 219 precios, sin plataformas ausentes ni combinaciones duplicadas.

Verificación de código: 242 pruebas de backend aprobadas y tres omitidas;
87 pruebas de frontend y 13 recorridos React/HTTP aprobados; compilación Vite
correcta. Las pruebas de cuentas usaron MySQL 8.4.13 local y catálogo MongoDB
emulado. La lectura de catálogo de producción se comprobó por separado.
No se ejecutaron pruebas visuales en dispositivos físicos.

Los datos de Atlas ya están aplicados. El retiro del proveedor externo y los
avisos de simulación requieren fusionar esta rama y desplegar backend/frontend.
