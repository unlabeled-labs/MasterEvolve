-- Reconciliación de ofertas cargadas vs. Gold
SELECT
    (SELECT COUNT(*) FROM silver_offers) AS silver_rows,
    (SELECT COALESCE(SUM(exact_matches_count + substitutes_count), 0) FROM gold_basket_retailer_summary) AS gold_rows;

-- Verificar que no haya totales en cestas incompletas
SELECT *
FROM gold_basket_retailer_summary
WHERE (is_complete_exact_basket = 0 AND total_exact_eur IS NOT NULL)
   OR (is_complete_with_subs_basket = 0 AND total_with_subs_eur IS NOT NULL);

-- Comprobar cuadre de conteos por fila
SELECT *
FROM gold_basket_retailer_summary
WHERE queries_total <> (exact_matches_count + substitutes_count + missing_count);
-- Ranking por cobertura exacta
SELECT
    retailer_display,
    queries_total,
    exact_matches_count,
    substitutes_count,
    missing_count,
    non_comparable_subs_count,
    total_exact_eur,
    total_with_subs_eur
FROM gold_basket_retailer_summary
ORDER BY exact_matches_count DESC, missing_count ASC, retailer_display ASC;