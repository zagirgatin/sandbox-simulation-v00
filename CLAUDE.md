# CLAUDE.md

## Project Overview

Customer Behavior Sandbox MVP — an agent-based simulation that generates synthetic customer populations and simulates 90 days of e-commerce behavior, including sales funnel events, email campaigns, and lifecycle transitions. All events are stored in PostgreSQL for downstream analytics.

**Language:** Python 3.x
**Database:** PostgreSQL (required)
**Dependencies:** `numpy>=1.24`, `psycopg2-binary>=2.9`

## Architecture

```
run.py                  Entry point — orchestrates setup and simulation
├── config.py           Centralized parameters (DB, segments, funnel, campaigns)
├── customers.py        Synthetic customer generation with correlated attributes
├── simulation.py       Main simulation loop (day-by-day orchestration)
│   ├── decision_engine.py   Probabilistic event generation and funnel logic
│   └── marketing.py         Campaign execution, targeting, email fatigue
├── db.py               PostgreSQL layer (schema DDL, batched inserts, queries)
└── analytics.sql       Post-simulation SQL queries for analysis
```

### Module Responsibilities

- **`config.py`** — Single source of truth for all simulation parameters: DB credentials, customer segments, funnel probabilities, campaign definitions, lifecycle rules, temporal patterns, noise settings.
- **`customers.py`** — Generates `NUM_CUSTOMERS` (default 10,000) synthetic customers with 5 latent segments (`price_hunters`, `loyal_regulars`, `impulse_buyers`, `window_shoppers`, `dormant`). Applies correlated demographics: age/income, age/digital_affinity, income/price_sensitivity, loyalty/price_sensitivity.
- **`simulation.py`** — `Simulation` class runs the day-by-day loop: triggers marketing campaigns, generates per-customer events via `DecisionEngine`, updates lifecycle stages, adds noise, and batch-inserts events.
- **`decision_engine.py`** — `DecisionEngine` class computes visit probability (modified by digital_affinity, day-of-week, lifecycle, campaign uplift), then walks the funnel: `page_view` → `product_view` → `add_to_cart` → `purchase`. Also handles email open/click cascades and noise injection (bots, duplicates, missing session IDs).
- **`marketing.py`** — `MarketingEngine` class manages campaign lifecycle: targeting by segment, email sending with fatigue modeling, active effect calculation with temporal decay.
- **`db.py`** — PostgreSQL interactions via `psycopg2`. Creates 4 tables (`customers`, `events`, `campaigns`, `campaign_sends`). Uses `execute_values` for batched inserts (default 5,000 rows/batch). Context-manager pattern for connections.
- **`analytics.sql`** — 12 ready-to-use SQL queries for post-simulation analysis (funnel conversion, campaign uplift, cohort analysis, etc.).

### Database Schema

4 tables with foreign key relationships:
- `customers` — demographics, psychographics, lifecycle stage
- `events` — timestamped behavioral events with JSONB properties and counterfactual flag
- `campaigns` — campaign metadata with JSONB config
- `campaign_sends` — per-customer email send records with open/click tracking

## How to Run

### Prerequisites
- Python 3.10+
- PostgreSQL running locally with a database named `customer_sandbox`
- Default connection: `localhost:5432`, user `postgres`, password `postgres` (configurable in `config.py`)

### Steps
```bash
pip install -r requirements.txt
python run.py
```

The simulation drops and recreates all tables on each run (`init_schema()` calls `DROP TABLE IF EXISTS CASCADE`).

## Code Conventions

- **Language:** Comments, docstrings, and print output are in Russian
- **Naming:** `snake_case` for functions, variables, and config keys
- **Configuration:** All tunable parameters live in `config.py` — do not scatter magic numbers in other modules
- **Random state:** A single `np.random.Generator` (seeded with `RANDOM_SEED = 42`) is passed through all modules for reproducibility
- **Customer state:** Runtime state (`last_activity_day`, `lifecycle_stage`, `purchase_count`, `total_spent`, `email_fatigue`) is mutated directly on customer dicts during simulation
- **DB operations:** Always use batched inserts via `execute_values`; use the `get_connection()` context manager for all database access
- **Event structure:** Events are dicts with keys: `customer_id`, `event_type`, `created_at`, `session_id`, `channel`, `campaign_id`, `properties` (JSON string), `would_have_happened_without_campaign`

## Key Design Decisions

- **Counterfactual tracking:** Each event carries a `would_have_happened_without_campaign` boolean for causal uplift measurement
- **Email fatigue:** Open rates degrade after N emails (`FATIGUE` config); fatigue value stored per-customer
- **Lifecycle transitions:** `new` → `active` (first event) → `dormant` (21 days inactive) → `churned` (45 days inactive); each stage has an activity multiplier
- **Campaign effects decay:** Email campaign uplift linearly decays over `uplift_decay_days`; discount campaigns are active only during their `duration_days` window
- **Noise injection:** Bot traffic (2%), duplicate events (0.5%), missing session IDs (1%) added for realism; bot events are filtered before DB insert due to FK constraints

## Testing

No automated tests exist. There is no test framework configured. When adding tests, `pytest` would be the conventional choice. Key areas to test:
- Customer generation distributions and correlations (`customers.py`)
- Funnel probability calculations (`decision_engine.py`)
- Campaign targeting and fatigue logic (`marketing.py`)
- Lifecycle state transitions (`simulation.py`)

## Linting / Formatting

No linting or formatting tools are configured. If adding tooling, standard choices would be `ruff` or `flake8` + `black`.

## Common Tasks

### Adjusting simulation parameters
Edit `config.py`. Key knobs: `NUM_CUSTOMERS`, `SIMULATION_DAYS`, `FUNNEL` probabilities, `CAMPAIGNS` list, `SEGMENTS` definitions.

### Adding a new campaign
Add a dict to the `CAMPAIGNS` list in `config.py`. Required fields depend on type:
- **email:** `id`, `type`, `start_day`, `duration_days`, `target_segments`, `reach_pct`, `open_rate_base`, `click_rate_base`, `visit_uplift`, `uplift_decay_days`, `conversion_uplift`
- **discount:** `id`, `type`, `start_day`, `duration_days`, `target_segments`, `discount_pct`, `visit_uplift`, `conversion_uplift`

### Adding a new event type
1. Add funnel logic in `DecisionEngine.generate_daily_events()` (`decision_engine.py`)
2. The event will automatically flow through the existing DB insert pipeline

### Adding a new customer segment
Add entry to `SEGMENTS` dict in `config.py` with `weight` and `(mean, std)` tuples for each psychographic parameter. Weights across all segments should sum to 1.0.

### Running analytics after simulation
Execute queries from `analytics.sql` against the `customer_sandbox` database.
