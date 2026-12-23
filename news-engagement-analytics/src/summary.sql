-- QUERY: channel_summary
SELECT channel, COUNT(*) AS articles, SUM(high_share) AS high_share_articles, AVG(CAST(high_share AS REAL)) AS high_share_rate, AVG(shares) AS mean_shares
FROM holdout GROUP BY channel ORDER BY articles DESC;
-- QUERY: monthly_summary
SELECT month, COUNT(*) AS articles, SUM(high_share) AS high_share_articles, AVG(CAST(high_share AS REAL)) AS high_share_rate, AVG(shares) AS mean_shares
FROM holdout GROUP BY month ORDER BY month;
-- QUERY: ranking_summary
SELECT 'Logistic regression' AS selection_method, SUM(model_selected) AS selected_articles, SUM(model_selected*high_share) AS selected_high_share, CAST(SUM(model_selected*high_share) AS REAL)/NULLIF(SUM(model_selected),0) AS precision FROM holdout
UNION ALL
SELECT 'Training channel-rate baseline', SUM(category_selected), SUM(category_selected*high_share), CAST(SUM(category_selected*high_share) AS REAL)/NULLIF(SUM(category_selected),0) FROM holdout;
