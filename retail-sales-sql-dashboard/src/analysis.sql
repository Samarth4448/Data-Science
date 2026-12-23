-- All returned orders contribute zero net revenue (simple complete-return assumption).
CREATE VIEW sales_base AS
SELECT o.*, c.region, p.category, p.product, p.unit_price,
       ROUND(o.quantity * p.unit_price * (1.0 - o.discount_pct / 100.0)
             * (1 - o.returned), 2) AS net_revenue
FROM orders o
JOIN customers c ON o.customer_id = c.customer_id
JOIN products p ON o.product_id = p.product_id;

CREATE VIEW kpis AS
SELECT ROUND(SUM(net_revenue), 2) AS net_revenue,
       COUNT(*) AS total_orders,
       COUNT(DISTINCT CASE WHEN returned = 0 THEN customer_id END) AS active_customers,
       ROUND(100.0 * AVG(returned), 2) AS return_rate_pct,
       ROUND(AVG(CASE WHEN returned = 0 THEN net_revenue END), 2) AS avg_completed_order_value
FROM sales_base;

CREATE VIEW monthly_trend AS
SELECT SUBSTR(order_date, 1, 7) AS month, ROUND(SUM(net_revenue), 2) AS net_revenue,
       COUNT(*) AS orders, ROUND(100.0 * AVG(returned), 2) AS return_rate_pct
FROM sales_base GROUP BY 1 ORDER BY 1;

CREATE VIEW regional_performance AS
SELECT region, ROUND(SUM(net_revenue), 2) AS net_revenue,
       COUNT(*) AS orders, ROUND(AVG(CASE WHEN returned=0 THEN net_revenue END),2) AS avg_completed_order_value
FROM sales_base GROUP BY region ORDER BY net_revenue DESC;

CREATE VIEW product_rank AS
WITH product_totals AS (
    SELECT product, category, ROUND(SUM(net_revenue), 2) AS net_revenue
    FROM sales_base GROUP BY product, category
)
SELECT *, DENSE_RANK() OVER (ORDER BY net_revenue DESC) AS revenue_rank,
       DENSE_RANK() OVER (PARTITION BY category ORDER BY net_revenue DESC) AS category_rank
FROM product_totals ORDER BY revenue_rank, product;

-- Month-1 repeat-purchase rate among customers acquired in a month.
-- Exclude December because January 2026 is outside the observed period.
CREATE VIEW cohort_retention AS
WITH purchases AS (
    SELECT DISTINCT customer_id, SUBSTR(order_date, 1, 7) AS month
    FROM sales_base WHERE returned = 0
), cohorts AS (
    SELECT customer_id, MIN(month) AS acquisition_month FROM purchases GROUP BY customer_id
), repeat_flags AS (
    SELECT a.customer_id, a.acquisition_month,
           MAX(CASE WHEN p.month = STRFTIME('%Y-%m', DATE(a.acquisition_month || '-01', '+1 month')) THEN 1 ELSE 0 END) AS repeat_next_month
    FROM cohorts a LEFT JOIN purchases p ON a.customer_id = p.customer_id
    WHERE acquisition_month < '2025-12'
    GROUP BY a.customer_id, a.acquisition_month
)
SELECT acquisition_month, COUNT(*) AS cohort_size, SUM(repeat_next_month) AS repeat_customers,
       ROUND(100.0 * AVG(repeat_next_month), 2) AS retention_pct
FROM repeat_flags GROUP BY acquisition_month ORDER BY acquisition_month;
