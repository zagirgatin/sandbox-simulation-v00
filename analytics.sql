-- ============================================================
-- АНАЛИТИЧЕСКИЕ ЗАПРОСЫ ДЛЯ ПЕСОЧНИЦЫ
-- Запускай после симуляции для анализа результатов
-- ============================================================

-- ── 1. ВОРОНКА КОНВЕРСИИ ─────────────────────────────────
-- Сколько клиентов прошло каждый этап воронки

SELECT
    'page_view'     AS step, COUNT(DISTINCT customer_id) AS users FROM events WHERE event_type = 'page_view'
UNION ALL
SELECT
    'product_view',          COUNT(DISTINCT customer_id)          FROM events WHERE event_type = 'product_view'
UNION ALL
SELECT
    'add_to_cart',           COUNT(DISTINCT customer_id)          FROM events WHERE event_type = 'add_to_cart'
UNION ALL
SELECT
    'purchase',              COUNT(DISTINCT customer_id)          FROM events WHERE event_type = 'purchase';


-- ── 2. КОНВЕРСИЯ ПО СЕГМЕНТАМ ────────────────────────────

SELECT
    c.segment,
    COUNT(DISTINCT c.id) AS total_customers,
    COUNT(DISTINCT e.customer_id) FILTER (WHERE e.event_type = 'page_view')    AS visitors,
    COUNT(DISTINCT e.customer_id) FILTER (WHERE e.event_type = 'purchase')     AS buyers,
    ROUND(100.0 * COUNT(DISTINCT e.customer_id) FILTER (WHERE e.event_type = 'purchase')
        / NULLIF(COUNT(DISTINCT c.id), 0), 2) AS conversion_pct
FROM customers c
LEFT JOIN events e ON c.id = e.customer_id
GROUP BY c.segment
ORDER BY conversion_pct DESC;


-- ── 3. КОГОРТНЫЙ RETENTION (понедельно) ──────────────────

WITH first_visit AS (
    SELECT customer_id, DATE_TRUNC('week', MIN(created_at)) AS cohort_week
    FROM events
    WHERE event_type = 'page_view'
    GROUP BY customer_id
),
weekly_activity AS (
    SELECT
        fv.cohort_week,
        DATE_TRUNC('week', e.created_at) AS activity_week,
        COUNT(DISTINCT e.customer_id) AS active_users
    FROM events e
    JOIN first_visit fv ON e.customer_id = fv.customer_id
    GROUP BY fv.cohort_week, DATE_TRUNC('week', e.created_at)
)
SELECT
    cohort_week::date,
    activity_week::date,
    EXTRACT(WEEK FROM activity_week - cohort_week)::int AS week_number,
    active_users
FROM weekly_activity
ORDER BY cohort_week, activity_week;


-- ── 4. UPLIFT ОТ EMAIL-КАМПАНИИ ─────────────────────────
-- Сравниваем получивших email vs не получивших
-- в окне 14 дней после кампании

WITH email_recipients AS (
    SELECT DISTINCT customer_id
    FROM campaign_sends
    WHERE campaign_id = 'email_welcome_d14'
),
post_campaign_window AS (
    SELECT e.customer_id, e.event_type
    FROM events e
    WHERE e.created_at BETWEEN '2025-01-14' AND '2025-01-28'
)
SELECT
    CASE WHEN er.customer_id IS NOT NULL THEN 'got_email' ELSE 'no_email' END AS group_name,
    COUNT(DISTINCT pcw.customer_id) FILTER (WHERE pcw.event_type = 'purchase') AS buyers,
    COUNT(DISTINCT c.id) AS total,
    ROUND(100.0 * COUNT(DISTINCT pcw.customer_id) FILTER (WHERE pcw.event_type = 'purchase')
        / NULLIF(COUNT(DISTINCT c.id), 0), 2) AS purchase_rate_pct
FROM customers c
LEFT JOIN email_recipients er ON c.id = er.customer_id
LEFT JOIN post_campaign_window pcw ON c.id = pcw.customer_id
GROUP BY 1;


-- ── 5. COUNTERFACTUAL АНАЛИЗ ─────────────────────────────
-- Истинный uplift: покупки, которые НЕ произошли бы без кампании

SELECT
    campaign_id,
    COUNT(*) AS total_purchases,
    COUNT(*) FILTER (WHERE would_have_happened_without_campaign = FALSE)
        AS incremental_purchases,
    ROUND(100.0 * COUNT(*) FILTER (WHERE would_have_happened_without_campaign = FALSE)
        / NULLIF(COUNT(*), 0), 2) AS incremental_pct
FROM events
WHERE event_type = 'purchase'
  AND campaign_id IS NOT NULL
GROUP BY campaign_id;


-- ── 6. REVENUE ПО ДНЯМ + ЭФФЕКТ ПРОМО ───────────────────

SELECT
    DATE(created_at) AS day,
    COUNT(*) AS purchases,
    ROUND(SUM((properties->>'order_value')::numeric), 2) AS revenue,
    ROUND(AVG((properties->>'order_value')::numeric), 2) AS avg_check,
    COUNT(*) FILTER (
        WHERE (properties->>'discount_applied')::boolean = true
    ) AS discounted_purchases
FROM events
WHERE event_type = 'purchase'
GROUP BY DATE(created_at)
ORDER BY day;


-- ── 7. LIFECYCLE ДИНАМИКА ────────────────────────────────

SELECT
    lifecycle_stage,
    COUNT(*) AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER(), 1) AS pct
FROM customers
GROUP BY lifecycle_stage
ORDER BY customers DESC;


-- ── 8. EMAIL FATIGUE — OPEN RATE ОТ КОЛИЧЕСТВА ПИСЕМ ─────

WITH email_counts AS (
    SELECT
        customer_id,
        COUNT(*) AS emails_received,
        COUNT(*) FILTER (WHERE opened) AS emails_opened
    FROM campaign_sends
    GROUP BY customer_id
)
SELECT
    emails_received,
    COUNT(*) AS customers,
    ROUND(AVG(100.0 * emails_opened / emails_received), 1) AS avg_open_rate_pct
FROM email_counts
GROUP BY emails_received
ORDER BY emails_received;


-- ── 9. CHANNEL MIX ──────────────────────────────────────

SELECT
    channel,
    COUNT(*) AS events,
    COUNT(DISTINCT customer_id) AS unique_users,
    COUNT(*) FILTER (WHERE event_type = 'purchase') AS purchases,
    ROUND(SUM((properties->>'order_value')::numeric)
        FILTER (WHERE event_type = 'purchase'), 2) AS revenue
FROM events
WHERE channel IS NOT NULL
GROUP BY channel
ORDER BY revenue DESC NULLS LAST;


-- ── 10. HOURLY PATTERN ──────────────────────────────────

SELECT
    EXTRACT(HOUR FROM created_at)::int AS hour,
    COUNT(*) AS events,
    COUNT(*) FILTER (WHERE event_type = 'purchase') AS purchases
FROM events
GROUP BY 1
ORDER BY 1;


-- ── 11. DAY-OF-WEEK PATTERN ─────────────────────────────

SELECT
    TO_CHAR(created_at, 'Dy') AS dow,
    EXTRACT(ISODOW FROM created_at)::int AS dow_num,
    COUNT(*) AS events,
    COUNT(DISTINCT customer_id) AS dau,
    COUNT(*) FILTER (WHERE event_type = 'purchase') AS purchases
FROM events
GROUP BY 1, 2
ORDER BY 2;


-- ── 12. TOP ПОКУПАТЕЛИ (RFM-style) ──────────────────────

SELECT
    c.id,
    c.segment,
    c.age,
    c.income::int,
    COUNT(e.id) FILTER (WHERE e.event_type = 'purchase') AS frequency,
    MAX(e.created_at) FILTER (WHERE e.event_type = 'purchase') AS last_purchase,
    ROUND(SUM((e.properties->>'order_value')::numeric)
        FILTER (WHERE e.event_type = 'purchase'), 2) AS monetary
FROM customers c
JOIN events e ON c.id = e.customer_id
GROUP BY c.id, c.segment, c.age, c.income
HAVING COUNT(e.id) FILTER (WHERE e.event_type = 'purchase') > 0
ORDER BY monetary DESC
LIMIT 20;
