-- List devices used by more than one distinct customer.
-- Compatible with SQLite 3.x (and DuckDB with STRING_AGG if adapted).
SELECT
    device_id,
    COUNT(DISTINCT customer) AS customer_count,
    GROUP_CONCAT(DISTINCT customer) AS customers,
    COUNT(*) AS tx_count,
    MIN(time_gmt7) AS first_seen,
    MAX(time_gmt7) AS last_seen
FROM transactions
GROUP BY device_id
HAVING COUNT(DISTINCT customer) > 1
ORDER BY customer_count DESC, tx_count DESC, device_id;
