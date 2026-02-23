# Customer Behavior Sandbox MVP

Реалистичная песочница для симуляции поведения клиентов и экспериментов
с маркетинговыми интервенциями.

## Архитектура

```
┌─────────────────────────────────────────────┐
│              Simulation Runner               │
│         (run.py — точка входа)               │
├─────────────────────────────────────────────┤
│   MarketingEngine      │   SimulationModel   │
│  (кампании, интервен-  │  (Mesa ABM, тики,   │
│   ции, таргетинг)      │   оркестрация)      │
├─────────────────────────────────────────────┤
│              DecisionEngine                  │
│  (вероятностные модели: визиты, воронка,     │
│   конверсии, timing событий)                 │
├─────────────────────────────────────────────┤
│              CustomerAgent                   │
│  (демография, психографика, состояние,       │
│   память, жизненный цикл)                   │
├─────────────────────────────────────────────┤
│              EventStore (PostgreSQL)          │
│  (customers, events, campaigns, метрики)     │
└─────────────────────────────────────────────┘
```

## Быстрый старт

### 1. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 2. Подготовка PostgreSQL

```bash
# Создай базу (или используй существующую)
createdb customer_sandbox

# Или через psql:
# CREATE DATABASE customer_sandbox;
```

### 3. Конфигурация

Отредактируй `config.py` — укажи свои параметры подключения к PostgreSQL.

### 4. Запуск

```bash
python run.py
```

## Что делает MVP

- Генерирует **10 000 клиентов** с коррелированными параметрами
  (возраст ↔ доход ↔ digital-активность)
- Симулирует **90 дней** поведения:
  - page_view → product_view → add_to_cart → purchase (воронка)
  - email_open → email_click → conversion (email-каскад)
  - app_open, form_submit
- Запускает **email-кампанию** на день 14 (таргетинг по сегменту)
- Запускает **скидочную акцию** на день 30 (массовая)
- Учитывает:
  - Сезонность (день недели, время суток)
  - Усталость от рассылок (fatigue)
  - Жизненный цикл клиента (new → active → dormant → churned)
  - Гетерогенность отклика (латентные сегменты)

## Аналитика после запуска

```sql
-- Конверсия воронки
SELECT event_type, COUNT(*) as cnt
FROM events
GROUP BY event_type
ORDER BY cnt DESC;

-- Когортный retention (по неделям)
SELECT
  DATE_TRUNC('week', first_event) as cohort_week,
  DATE_TRUNC('week', e.created_at) as activity_week,
  COUNT(DISTINCT e.customer_id) as active_users
FROM events e
JOIN (
  SELECT customer_id, MIN(created_at) as first_event
  FROM events GROUP BY customer_id
) f ON e.customer_id = f.customer_id
GROUP BY 1, 2
ORDER BY 1, 2;

-- Uplift от email-кампании
SELECT
  c.segment,
  COUNT(DISTINCT e.customer_id) FILTER (WHERE e.event_type = 'purchase') as buyers,
  COUNT(DISTINCT c.id) as total,
  ROUND(100.0 * COUNT(DISTINCT e.customer_id)
    FILTER (WHERE e.event_type = 'purchase') / COUNT(DISTINCT c.id), 2) as conversion_pct
FROM customers c
LEFT JOIN events e ON c.id = e.customer_id
  AND e.created_at BETWEEN '2025-01-14' AND '2025-01-28'
GROUP BY c.segment;
```

## Расширение

- Добавить push-уведомления, ретаргетинг
- Подключить LLM-агентов для подвыборки клиентов
- Интегрировать A/B тест фреймворк
- Добавить social graph (WOM-эффекты)
- Калибровать на реальных данных через SDV
