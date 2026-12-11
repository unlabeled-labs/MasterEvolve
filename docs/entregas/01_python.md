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

## 4. Revisión acotada (4 puntos solicitados)

### 4.1 Uso de los datos de Superfudis
- El uso de la API pública de Superfudis (`superfudis.com`) para consultas acotadas está respaldado por su documentación de API y sus *Términos y condiciones de uso* (última actualización: 17 de septiembre de 2026), orientados a consultas de consumidores o asistentes con un máximo de 10 productos por petición y 3 peticiones por minuto e IP.
- Quedan expresamente excluidos la extracción masiva del catálogo y la redistribución comercial de los datos. Los precios tienen carácter informativo y deben contrastarse en cada supermercado.
- En el proyecto se mantienen las credenciales fuera del repositorio (`.env` ignorado) y se conservan las muestras de prueba dentro del repositorio privado del máster sin redistribución externa.

### 4.2 Prueba con 4 productos de la captura (`compare_basket_20261207T183703Z_base.json`)

Se analizan los 4 primeros productos de la captura para comprobar si se compara exactamente el mismo producto y tamaño, y en qué supermercados se puede calcular la cesta completa:

#### 1. `arroz redondo 1 kg`
- **Producto de referencia:** Arroz redondo SOS 1 kg (`1000 g`, EAN `8410830001016`).
- **Cobertura:** 8 de 9 supermercados (falta en **Ahorramás**).
- **Comparabilidad de producto y tamaño:** Todos tienen el mismo peso (`1000 g`), pero no todos son la misma marca:
  - **Coincidencia exacta (5 tiendas):** Alcampo, BM, Carrefour, Dia y Eroski ofrecen el mismo paquete SOS a `1,88 €/kg`.
  - **Sustitutos (3 tiendas):** Mercadona ofrece Hacendado (`1,15 €`), y Consum y El Corte Inglés ofrecen La Fallera (`1,69 €`).

#### 2. `aceite de oliva virgen extra 1 litro`
- **Producto de referencia:** Aceite de oliva virgen extra Carbonell 1 l (`1000 ml`, EAN `8410010260042`).
- **Cobertura:** 9 de 9 supermercados.
- **Comparabilidad de producto y tamaño:** Todos tienen el mismo volumen (`1000 ml`), aunque varía la marca en una tienda:
  - **Coincidencia exacta (8 tiendas):** Ahorramás (`4,89 €`), Alcampo (`6,89 €`), BM, Carrefour, El Corte Inglés, Eroski (`7,25 €`), Consum y Dia (`7,69 €`).
  - **Sustituto (1 tienda):** Mercadona ofrece Hacendado (`4,00 €/l`).

#### 3. `leche entera brik 1 l`
- **Producto de referencia:** Leche entera ecológica Puleva brik 1 l (`1000 ml`, EAN `8411700603774`).
- **Cobertura:** 5 de 9 supermercados (falta en **Mercadona, Eroski, Dia y Ahorramás**).
- **Comparabilidad de producto y tamaño:** Todos son briks de `1000 ml`, pero cambia la gama en una tienda:
  - **Coincidencia exacta (4 tiendas):** BM (`1,55 €`), Consum (`1,55 €`), Carrefour (`1,59 €`) y Alcampo (`1,64 €`).
  - **Sustituto (1 tienda):** El Corte Inglés ofrece Puleva clásica con vitamina A+D (no ecológica) a `1,09 €/l`.

#### 4. `tomate triturado 400 g`
- **Producto de referencia:** Tomate Triturado Natural Lata Orlando 400 g (`400 g`, EAN `8410066001026`).
- **Cobertura:** 5 de 9 supermercados (falta en **Mercadona, Carrefour, Eroski y Ahorramás**).
- **Comparabilidad de producto y tamaño:** Aquí **no** se compara ni el mismo producto ni el mismo formato en todas las tiendas:
  - **Coincidencia exacta (4 tiendas):** Alcampo (`1,54 €`), Consum (`1,59 €`), Dia (`1,59 €`) y BM (`2,05 €`), todos con lata de `400 g` y precio por kilo calculado (`3,85–5,13 €/kg`).
  - **Sustituto no homogéneo (1 tienda):** El Corte Inglés devuelve *Tomate frito pack de 3* (`3,00 €`), que es otro producto (frito en lugar de triturado) y viene sin volumen ni precio por kilo informado (`volume_total: null`, `eur_per_unit: null`).


### 4.3 Resultado de cesta completa y enfoque de *Ahorrando*

- **¿Dónde se puede calcular la cesta completa de estos 4 productos?**
  - **Sin aceptar sustitutos (cesta 100 % exacta):** Solo en **Alcampo** (`11,95 €`) y **BM** (`12,73 €`).
  - **Aceptando sustitutos cuando falta el exacto:** Se suma **Consum** (`12,52 €`, sustituyendo el arroz SOS por La Fallera del mismo peso).
  - **Tiendas con cesta incompleta (6 de 9):** En Mercadona faltan 2 productos; en Carrefour, Dia y El Corte Inglés falta 1 producto; y en Eroski y Ahorramás faltan 3.
- **Cómo aprovecha esto *Ahorrando*:**
  - En lugar de mezclar precios sin avisar, *Ahorrando* prioriza la **comparación estricta** (mismo producto y tamaño) y solo aplica un **sustituto como respaldo** cuando la tienda no dispone del artículo exacto, marcándolo de forma visible (y bloqueando sustitutos que cambian de formato o no tienen unidad comparable).
