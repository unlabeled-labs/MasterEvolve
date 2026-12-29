-- 1. Dimensiones idempotentes desde silver_offers
INSERT INTO dim_retailer (retailer_norm, retailer_display)
SELECT
    s.retailer_norm,
    s.retailer
FROM silver_offers s
JOIN (
    SELECT retailer_norm, MAX(ingested_at_utc) AS max_ts
    FROM silver_offers
    GROUP BY retailer_norm
) latest
  ON latest.retailer_norm = s.retailer_norm
 AND latest.max_ts = s.ingested_at_utc
ON CONFLICT (retailer_norm) DO UPDATE
SET retailer_display = excluded.retailer_display;

INSERT INTO dim_query (ingested_at_utc, query, item_order, ref_ean)
SELECT
    s.ingested_at_utc,
    s.query,
    MIN(s.item_order) AS item_order,
    MIN(s.ref_ean) AS ref_ean
FROM silver_offers s
GROUP BY s.ingested_at_utc, s.query
ON CONFLICT (ingested_at_utc, query) DO UPDATE
SET item_order = excluded.item_order,
    ref_ean    = excluded.ref_ean;

-- 2. Reconstrucción materializada de Gold (sin FILTER ni DISTINCT ON)
DELETE FROM gold_basket_retailer_summary;

WITH captures AS (
    SELECT DISTINCT ingested_at_utc FROM dim_query
),
grid AS (
    SELECT
        c.ingested_at_utc,
        q.query,
        r.retailer_norm,
        r.retailer_display
    FROM captures c
    JOIN dim_query q
      ON q.ingested_at_utc = c.ingested_at_utc
    CROSS JOIN dim_retailer r
),
joined AS (
    SELECT
        g.ingested_at_utc,
        g.retailer_norm,
        g.retailer_display,
        g.query,
        o.price_eur,
        o.is_exact_match,
        o.has_unit_price,
        CASE WHEN o.retailer_norm IS NOT NULL THEN 1 ELSE 0 END AS has_offer
    FROM grid g
    LEFT JOIN silver_offers o
      ON o.ingested_at_utc = g.ingested_at_utc
     AND o.query = g.query
     AND o.retailer_norm = g.retailer_norm
)
INSERT INTO gold_basket_retailer_summary (
    ingested_at_utc,
    retailer_norm,
    retailer_display,
    queries_total,
    exact_matches_count,
    substitutes_count,
    missing_count,
    non_comparable_subs_count,
    is_complete_exact_basket,
    is_complete_with_subs_basket,
    total_exact_eur,
    total_with_subs_eur
)
SELECT
    ingested_at_utc,
    retailer_norm,
    retailer_display,
    COUNT(*) AS queries_total,
    SUM(CASE WHEN has_offer = 1 AND is_exact_match = 1 THEN 1 ELSE 0 END) AS exact_matches_count,
    SUM(CASE WHEN has_offer = 1 AND is_exact_match = 0 THEN 1 ELSE 0 END) AS substitutes_count,
    SUM(CASE WHEN has_offer = 0 THEN 1 ELSE 0 END) AS missing_count,
    SUM(CASE WHEN has_offer = 1 AND is_exact_match = 0 AND has_unit_price = 0 THEN 1 ELSE 0 END) AS non_comparable_subs_count,
    CASE
        WHEN SUM(CASE WHEN has_offer = 1 AND is_exact_match = 1 THEN 1 ELSE 0 END) = COUNT(*) THEN 1
        ELSE 0
    END AS is_complete_exact_basket,
    CASE
        WHEN SUM(CASE WHEN has_offer = 1 THEN 1 ELSE 0 END) = COUNT(*) THEN 1
        ELSE 0
    END AS is_complete_with_subs_basket,
    CASE
        WHEN SUM(CASE WHEN has_offer = 1 AND is_exact_match = 1 THEN 1 ELSE 0 END) = COUNT(*)
        THEN ROUND(SUM(CASE WHEN has_offer = 1 AND is_exact_match = 1 THEN price_eur ELSE 0.0 END), 2)
    END AS total_exact_eur,
    CASE
        WHEN SUM(CASE WHEN has_offer = 1 THEN 1 ELSE 0 END) = COUNT(*)
        THEN ROUND(SUM(CASE WHEN has_offer = 1 THEN price_eur ELSE 0.0 END), 2)
    END AS total_with_subs_eur
FROM joined
GROUP BY ingested_at_utc, retailer_norm, retailer_display;