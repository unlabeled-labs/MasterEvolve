# Datos del proyecto — Ahorrando

## Cómo obtener la muestra
1. Crea un archivo `.env` local (fuera del repositorio) con las variables de acceso necesarias, como `SUPERFUDIS_BASE_URL` y, si aplica, `SUPERFUDIS_BEARER_TOKEN`.
2. Instala las dependencias del entorno (por ejemplo, `requests`).
3. Ejecuta el script de captura en Bronze (`01_bronze.py`), que respeta el límite de 3 peticiones por minuto y guarda los JSON sin modificar.

## Dónde se guardan las capturas
- Las respuestas crudas con sus metadatos de captura se guardan en `data/bronze/superfudis/`.
- Se conservan dos pruebas de comparativa de cesta (`E:\EVOLVE\TFM\MasterEvolve\data\bronze\superfudis\compare_basket_20261207T142920Z_exp1_inicial.json` y
`E:\EVOLVE\TFM\MasterEvolve\data\bronze\superfudis\compare_basket_20261207T183703Z_base.json`).

## Variables principales
- `basket_query` y `basket_quantity`: producto buscado y cantidad pedida en la cesta.
- `retailer`: supermercado que devuelve la oferta.
- `offer_name`, `brand` y `ean`: nombre, marca y código de barras de la oferta.
- `price_eur`, `eur_per_unit` y `comparison_unit`: precio en euros, precio por unidad y unidad de comparación.
- `match_type`: tipo de coincidencia devuelto por la API (por ejemplo, `exact_ean`, `exact_master` o `substitute`).
- `unavailable_retailers`: supermercados sin oferta devuelta para el producto.