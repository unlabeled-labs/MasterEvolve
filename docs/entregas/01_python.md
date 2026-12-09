# Entrega 1 — Python: fuentes de datos, EDA y limpieza

## 1. Idea candidata y datos necesarios
- **Idea candidata:** Ahorrando (comparar precios de una cesta de compra entre supermercados).
- **Datos necesarios:** Ofertas de productos de compra, precios (`price_eur` y `eur_per_unit`), supermercado (`retailer`), disponibilidad y tipo de coincidencia (`match_type`).
- **Estado actual:** Tenemos muestras reales guardadas en Bronze desde la API de Superfudis; queda pendiente completar el EDA/limpieza y confirmar la idea definitiva antes de SQL.

## 2. Ficha de la fuente: Superfudis API
- **Origen y acceso:** API HTTP de Superfudis (`v0.2.0`, endpoint `/api/v1/compare-basket`), consultada mediante `POST` en JSON con control de ritmo (3 peticiones/minuto) y guardada en JSON.
- **Condiciones de uso:** Pendiente de verificar los términos o licencia de uso de la API (si permiten transformación, redistribución o publicación de muestras). No se asume permiso sin comprobarlo.
- **Protección y privacidad:** Los datos son ofertas de productos de supermercado y no incluyen datos personales ni de pago. Las credenciales (`.env`) quedan fuera del repositorio.
- **Frecuencia y cobertura:** Cada captura es una foto puntual del momento de la consulta sobre hasta 9 supermercados; la cobertura cambia según el producto y cómo se escriba la búsqueda.
- **Granularidad y variables:** Cada elemento de `items` corresponde a un producto de la cesta y contiene sus `offers` (ofertas por supermercado) y `unavailable_retailers`.

## 3. Observaciones iniciales en Bronze
- En la segunda captura (`compare_basket_20261207T183703Z_base.json`), 4 productos devuelven entre 5 y 9 ofertas y otros 4 devuelven solo 1 oferta.
- Hay ofertas marcadas como `substitute` y campos nulos en algunos registros (como `ean` o `eur_per_unit`).
- Pendiente completar el EDA detallado, la limpieza y la conclusión final sobre viabilidad.