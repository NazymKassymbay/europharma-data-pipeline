SELECT 'categories' AS tbl, COUNT(*) AS rows FROM categories
UNION ALL SELECT 'products', COUNT(*) FROM products
UNION ALL SELECT 'price_history', COUNT(*) FROM price_history
UNION ALL SELECT 'pipeline_runs', COUNT(*) FROM pipeline_runs;

SELECT c.category_name, COUNT(*) AS products, ROUND(AVG(p.price_kzt)) AS avg_price_kzt
FROM products p
JOIN categories c ON p.category_slug = c.category_slug
GROUP BY c.category_name
ORDER BY products DESC;

SELECT name, old_price_kzt, price_kzt, discount_pct
FROM products
WHERE is_discounted = 1
ORDER BY discount_pct DESC
LIMIT 10;

SELECT manufacturer, COUNT(*) AS products, MIN(price_kzt) AS min_price, MAX(price_kzt) AS max_price
FROM products
WHERE manufacturer <> 'Unknown'
GROUP BY manufacturer
HAVING COUNT(*) >= 10
ORDER BY products DESC;

SELECT category_slug, name, price_kzt, price_rank
FROM (
    SELECT category_slug, name, price_kzt,
           RANK() OVER (PARTITION BY category_slug ORDER BY price_kzt DESC) AS price_rank
    FROM products
)
WHERE price_rank <= 3
ORDER BY category_slug, price_rank;

WITH tablets AS (
    SELECT category_slug, price_per_unit_kzt
    FROM products
    WHERE dosage_form = 'tablet' AND pack_size IS NOT NULL
)
SELECT c.category_name, COUNT(*) AS tablet_products, ROUND(AVG(t.price_per_unit_kzt), 1) AS avg_price_per_tablet
FROM tablets t
JOIN categories c ON t.category_slug = c.category_slug
GROUP BY c.category_name
ORDER BY avg_price_per_tablet DESC;

SELECT CASE is_prescription WHEN 1 THEN 'prescription' ELSE 'OTC' END AS type,
       COUNT(*) AS products, ROUND(AVG(price_kzt)) AS avg_price_kzt
FROM products
GROUP BY is_prescription;

SELECT p.name, h.snapshot_date, h.price_kzt
FROM price_history h
JOIN products p ON p.product_id = h.product_id
ORDER BY p.product_id, h.snapshot_date
LIMIT 10;

SELECT * FROM pipeline_runs ORDER BY run_id;
