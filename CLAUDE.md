# CLAUDE.md

## Project Overview

Customer Behavior Sandbox MVP — симулятор поведения клиентов в e-commerce. Генерирует 10 000 синтетических клиентов и моделирует 90 дней их взаимодействия с интернет-магазином, включая маркетинговые кампании.

## Tech Stack

- Python 3
- PostgreSQL (psycopg2-binary)
- NumPy

## Project Structure

| Файл | Назначение |
|---|---|
| `run.py` | Точка входа: инициализация БД, генерация клиентов, запуск симуляции |
| `config.py` | Все параметры симуляции: сегменты, воронка, кампании, lifecycle |
| `customers.py` | Генерация синтетической популяции клиентов |
| `simulation.py` | Основной цикл симуляции по дням |
| `decision_engine.py` | Вероятностный движок генерации событий |
| `marketing.py` | Маркетинговый движок: кампании, email, усталость |
| `db.py` | Слой работы с PostgreSQL |
| `analytics.sql` | SQL-запросы для анализа результатов |

## Setup & Run

```bash
pip install -r requirements.txt
createdb customer_sandbox
python run.py
```

БД по умолчанию: `localhost:5432`, user=`postgres`, password=`postgres`. Настройки в `config.py`.

## Key Concepts

- **5 клиентских сегментов**: price_hunters, loyal_regulars, impulse_buyers, window_shoppers, dormant
- **Воронка**: visit → page_view → product_view → add_to_cart → purchase
- **Lifecycle**: new → active → dormant (21 день без активности) → churned (45 дней)
- **Кампании**: email-кампания (день 14), промо-скидка (день 30, 5 дней)
- **Шум**: 2% бот-трафик, 0.5% дубли, 1% потерянные session_id
- **Counterfactual**: каждое событие хранит `would_have_happened_without_campaign`

## Development Notes

- Тестов и линтинга пока нет
- Зависимости: `numpy>=1.24`, `psycopg2-binary>=2.9`
