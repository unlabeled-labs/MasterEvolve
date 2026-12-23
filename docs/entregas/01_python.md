# Entrega 1 — Python: fuentes de datos, EDA y limpieza

## 1. Idea candidata y datos necesarios
- **Idea candidata:** Ahorrando (comparar precios de una cesta de compra entre supermercados).
- **Datos necesarios:** Ofertas de productos de compra, precios (`price_eur` y `eur_per_unit`), supermercado (`retailer`), disponibilidad y tipo de coincidencia (`match_type`).
- **Estado actual:** Muestras guardadas en Bronze (`compare_basket_20261207T183703Z_base.json`) y prueba de 4 productos pasada al cuaderno [notebooks/01_eda_cesta_4_productos.ipynb](notebooks/01_eda_cesta_4_productos.ipynb) con tabla por producto y tienda.

## 2. Ficha de la fuente: Superfudis API
- **Origen y acceso:** API HTTP de Superfudis (`v0.2.0`, `/api/v1/compare-basket`), consultada por `POST` en JSON con control de ritmo (3 req/min, máx. 10 ítems).
- **Condiciones de uso:** Verificadas en los términos del 17/09/2026: uso permitido para consultas acotadas de consumidor/asistente; prohibidas la extracción masiva y la redistribución comercial. Precios informativos.
- **Protección y privacidad:** Sin datos personales ni de pago. Credenciales (`.env`) fuera del repositorio y muestras en repo privado académico.
- **Frecuencia y cobertura:** Foto puntual de hasta 9 supermercados; varía según producto y consulta.
- **Granularidad y variables:** Cada `item` incluye `offers` y `unavailable_retailers`.

## 3. Observaciones iniciales en Bronze
- En `compare_basket_20261207T183703Z_base.json`, 4 productos tienen entre 5 y 9 ofertas y 4 tienen solo 1 oferta.
- Hay ofertas `substitute` y nulos puntuales.
- El detalle fila a fila (producto × tienda, exactas vs. sustitutos) está en [notebooks/01_eda_cesta_4_productos.ipynb](notebooks/01_eda_cesta_4_productos.ipynb).

## 4. Revisión acotada (4 puntos)

### 4.1 Arroz redondo 1 kg
- **Referencia:** Arroz redondo SOS 1 kg (`1000 g`, EAN `8410830001016`). Cobertura: 8/9 (falta `ahorramas`).
- **Exactas (5):** Alcampo, BM, Carrefour, Dia, Eroski (`1,88 €/kg`).
- **Sustitutos (3):** Mercadona (`1,15 €`, Hacendado); Consum y El Corte Inglés (`1,69 €`, La Fallera).

### 4.2 Aceite de oliva virgen extra 1 litro
- **Referencia:** Carbonell 1 l (`1000 ml`, EAN `8410010260042`). Cobertura: 9/9.
- **Exactas (8):** `ahorramas` (`4,89 €`), Alcampo (`6,89 €`), BM/Carrefour/El Corte Inglés/Eroski (`7,25 €`), Consum/Dia (`7,69 €`).
- **Sustituto (1):** Mercadona (`4,00 €/l`, Hacendado).

### 4.3 Leche entera brik 1 l
- **Referencia:** Puleva ecológica 1 l (`1000 ml`, EAN `8411700603774`). Cobertura: 5/9 (faltan Mercadona, Eroski, Dia, `ahorramas`).
- **Exactas (4):** BM (`1,55 €`), Consum (`1,55 €`), Carrefour (`1,59 €`), Alcampo (`1,64 €`).
- **Sustituto (1):** El Corte Inglés (`1,09 €/l`, Puleva clásica A+D).

### 4.4 Tomate triturado 400 g
- **Referencia:** Orlando lata 400 g (`400 g`, EAN `8410066001026`). Cobertura: 5/9 (faltan Mercadona, Carrefour, Eroski, `ahorramas`).
- **Exactas (4):** Alcampo (`1,54 €`), Consum (`1,59 €`), Dia (`1,59 €`), BM (`2,05 €`).
- **Sustituto no homogéneo (1):** El Corte Inglés (`3,00 €`, *tomate frito pack de 3*, sin `eur_per_unit`).

## 5. Cesta completa y enfoque de Ahorrando
- **Cesta exacta (4/4 sin sustitutos):** Alcampo (`11,95 €`) y BM (`12,73 €`).
- **Cesta completa con sustitutos (0 faltantes en JSON):** Se suman Consum (`12,52 €`, 1 sustituto) y El Corte Inglés (`13,03 €`, 3 sustitutos, incluyendo el pack de tomate sin `eur_per_unit`).
- **Cesta incompleta:** Carrefour y Dia (1 faltante), Mercadona y Eroski (2 faltantes), `ahorramas` (3 faltantes).
- **Regla en Ahorrando:** Priorizar exactos; usar `substitute` solo como respaldo visible y bloquear/avisar cuando cambie el formato o falte unidad comparable.