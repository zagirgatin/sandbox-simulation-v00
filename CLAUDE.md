# CLAUDE.md

## Project Overview

Customer Behavior Sandbox MVP — a realistic agent-based simulation engine that models 10,000 customer journeys over 90 days. It generates synthetic behavioral event data (page views, product views, cart additions, purchases) with marketing campaign interventions (email, discounts), stores everything in PostgreSQL, and supports post-hoc analytics via SQL.

The documentation and UI strings are in **Russian**; code identifiers and architecture are language-neutral.

## Architecture

```
run.py                 Entry point — orchestrates the full pipeline
  ├── config.py        Single source of truth for all simulation parameters
  ├── customers.py     Synthetic population generation with correlated attributes
  ├── db.py            PostgreSQL schema, batch inserts, query helpers
  ├── simulation.py    Main simulation loop (day-by-day orchestration)
  │   ├── decision_engine.py   Probabilistic event generation per customer per day
  │   └── marketing.py         Campaign targeting, email execution, fatigue tracking
  └── analytics.sql    12 pre-built SQL queries for post-simulation analysis
```

### Data Flow

```
config.py (parameters)
    │
    v
generate_customers(rng) → list[dict]  (10K customers with correlated demographics)
    │
    v
insert_customers() → list[int]  (PostgreSQL IDs)
    │
    v
Simulation.run()
    ├── MarketingEngine.get_campaigns_for_day() / execute_email_campaign()
    ├── DecisionEngine.generate_daily_events()  (probabilistic funnel)
    ├── insert_events_batch()  (5K batch inserts)
    └── _update_lifecycle()  (new → active → dormant → churned)
    │
    v
analytics.sql  (post-hoc analysis in PostgreSQL)
```

### Database Schema (PostgreSQL)

Four tables with foreign key relationships:

- **customers** — demographics, psychographics (0-1 floats), lifecycle stage
- **events** — behavioral events with JSONB `properties`, counterfactual flag, FK to customers
- **campaigns** — campaign metadata with JSONB `config`
- **campaign_sends** — per-customer email send records (opened, clicked)

Key indexes: segment, lifecycle_stage, customer_id, event_type, created_at, campaign_id (partial).

## How to Run

### Prerequisites

- Python 3.10+
- PostgreSQL running locally (default: `localhost:5432`)
- Database `customer_sandbox` created

### Setup

```bash
pip install -r requirements.txt
createdb customer_sandbox      # or: CREATE DATABASE customer_sandbox;
```

### Configuration

Edit `config.py` to set PostgreSQL connection details (`DB_CONFIG` dict) and simulation parameters.

### Execution

```bash
python run.py
```

This drops and recreates all tables, generates 10K customers, runs a 90-day simulation, and prints summary statistics. Data persists in PostgreSQL for analysis with `analytics.sql`.

## Dependencies

Runtime (requirements.txt):
- `numpy>=1.24` — random sampling, statistical distributions
- `psycopg2-binary>=2.9` — PostgreSQL client

Standard library: `datetime`, `time`, `json`, `uuid`, `contextlib`, `collections`

## File-by-File Reference

| File | Lines | Purpose |
|------|-------|---------|
| `config.py` | 156 | All simulation parameters: DB config, segments, funnel probabilities, campaigns, lifecycle, fatigue, noise |
| `run.py` | 75 | Entry point: init DB → generate customers → run simulation → print stats |
| `customers.py` | 111 | Population generation with correlated attributes (age↔income, age↔digital, income↔price sensitivity) |
| `db.py` | 236 | PostgreSQL DDL, batch inserts via `execute_values`, query helpers. Context-managed connections |
| `decision_engine.py` | 301 | `DecisionEngine` class: daily event generation, email cascade, noise injection, channel selection |
| `simulation.py` | 195 | `Simulation` class: day-by-day loop, lifecycle updates, logging, final statistics |
| `marketing.py` | 166 | `MarketingEngine` class: campaign scheduling, email execution, fatigue modeling, effect calculation |
| `analytics.sql` | 207 | 12 SQL queries: funnel, cohort retention, uplift, counterfactual, revenue, fatigue, channel mix, RFM |

## Key Domain Concepts

- **Latent segments**: 5 customer segments (`price_hunters`, `loyal_regulars`, `impulse_buyers`, `window_shoppers`, `dormant`) with different psychographic distributions
- **Funnel**: `page_view → product_view → add_to_cart → purchase` with conditional probabilities modified by customer attributes
- **Counterfactual tracking**: Each event records `would_have_happened_without_campaign` (boolean) for causal uplift measurement
- **Email fatigue**: Open rates degrade after 3+ emails (15% per extra email, max 70% reduction)
- **Lifecycle**: Time-based transitions — active→dormant (21 days inactive), dormant→churned (45 days)
- **Noise injection**: 2% bot traffic, 0.5% duplicate events, 1% missing session IDs

## Code Conventions

### Naming
- Functions and variables: `snake_case`
- Classes: `PascalCase` (`DecisionEngine`, `MarketingEngine`, `Simulation`)
- Constants: `UPPER_CASE` (`SIMULATION_DAYS`, `NUM_CUSTOMERS`, `DB_CONFIG`)
- Private methods: `_leading_underscore` (`_lifecycle_multiplier`, `_sample_timestamp`)

### Patterns
- **Dependency injection**: NumPy `rng` (Generator) is created once with `RANDOM_SEED=42` and passed to all engines for reproducibility
- **Context managers**: `get_connection()` wraps PostgreSQL connections with auto-commit/rollback
- **Batch operations**: All DB inserts use `psycopg2.extras.execute_values` with configurable `BATCH_INSERT_SIZE` (5,000)
- **Dict-based entities**: Customers and events are plain `dict`s, not dataclasses or ORM models
- **Mutable customer state**: Runtime fields (`last_activity_day`, `lifecycle_stage`, `purchase_count`, `total_spent`) are added to customer dicts during simulation
- **Probabilistic decisions**: All behavioral outcomes are determined by `rng.random() < probability` comparisons

### Style
- Module-level docstrings in Russian
- Minimal type hints (some in function signatures, e.g., `rng: np.random.Generator`)
- Comments in Russian, placed strategically (not on every line)
- No test suite, no linting config, no CI/CD
- Flat project structure (all modules in root directory)
- Imports at top of file, `from config import ...` pattern for pulling specific constants

## Common Modification Tasks

### Adding a new customer segment
1. Add entry to `SEGMENTS` dict in `config.py` with `weight` and psychographic `(mean, std)` tuples
2. Ensure weights across all segments sum to 1.0
3. No code changes needed — `customers.py` reads segments dynamically

### Adding a new campaign
1. Add entry to `CAMPAIGNS` list in `config.py`
2. For email campaigns: include `open_rate_base`, `click_rate_base`, `visit_uplift`, `conversion_uplift`
3. For discount campaigns: include `discount_pct`, `visit_uplift`, `conversion_uplift`
4. Campaign targeting, execution, and effect calculation are handled generically by `marketing.py`

### Adding a new event type
1. Add generation logic in `DecisionEngine.generate_daily_events()` (`decision_engine.py`)
2. Use `self._make_event()` helper to create the event dict
3. Events are stored generically — no schema change needed (JSONB `properties` for custom fields)

### Modifying funnel probabilities
1. Edit `FUNNEL` dict in `config.py`
2. Probability modifiers based on customer attributes are in `decision_engine.py`

### Changing database connection
1. Edit `DB_CONFIG` dict in `config.py` (host, port, dbname, user, password)

## Important Notes

- `init_schema()` **drops all tables** on every run — data is not preserved between runs
- Bot events (customer_id=None) are generated for realism but filtered out before DB insert due to FK constraints
- The `import json` inside `simulation.py:run()` (line 90) is a deferred import within a loop — consider moving to top-level if refactoring
- All monetary values are in RUB (Russian rubles)
- Simulation start date defaults to `2025-01-01` in config
