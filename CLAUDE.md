# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Customer Behavior Sandbox — an agent-based simulation of customer behavior with marketing interventions. Generates synthetic customers, runs a day-by-day simulation (90 days, 10K customers), records all events into PostgreSQL, and provides SQL analytics.

Language: Russian (comments, logs, README). Code identifiers and config keys are in English.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run the full simulation (requires PostgreSQL running with `customer_sandbox` database)
python run.py
```

There are no tests, linters, or build steps configured.

## Architecture

The simulation runs as a single-pass pipeline: `run.py` → init schema → generate customers → insert into DB → run simulation loop.

**Key data flow per simulation day:**
1. `MarketingEngine.get_campaigns_for_day()` checks which campaigns fire today
2. Email campaigns execute immediately, recording sends via `DecisionEngine.process_email_send()`
3. For each customer, `MarketingEngine.get_active_effects()` computes cumulative campaign effects (visit uplift, conversion uplift, discount)
4. `DecisionEngine.generate_daily_events()` probabilistically generates the event funnel for that customer
5. Noise layer adds bot traffic, duplicates, and missing session IDs
6. Events batch-inserted into PostgreSQL

**Core modules:**

- **`config.py`** — all simulation parameters in one place: DB connection, segment definitions (5 latent segments with psychographic distributions), funnel probabilities, temporal patterns, campaign configs, lifecycle thresholds, fatigue settings, noise ratios
- **`customers.py`** — generates synthetic population with correlated attributes (age↔income, age↔digital_affinity, income↔price_sensitivity); assigns latent segments
- **`decision_engine.py`** — probabilistic funnel: visit decision → page_view → product_view → add_to_cart → purchase, modified by customer traits, lifecycle stage, day-of-week, active campaign effects. Also handles email open/click cascades and noise injection
- **`marketing.py`** — campaign orchestration: targeting by segment, reach sampling, email fatigue tracking, effect decay over time. Two campaign types: `email` (one-shot with uplift decay) and `discount` (active for duration window)
- **`simulation.py`** — day-by-day loop orchestrator; manages customer lifecycle transitions (new→active→dormant→churned based on inactivity thresholds)
- **`db.py`** — PostgreSQL layer using psycopg2; schema DDL (customers, events, campaigns, campaign_sends), batch inserts via `execute_values`
- **`analytics.sql`** — 12 post-simulation SQL queries (funnel, cohort retention, campaign uplift, counterfactual analysis, RFM, channel mix, temporal patterns)

**Customer state is mutable dicts** passed by reference through all modules. Each customer dict accumulates runtime fields (`db_id`, `last_activity_day`, `lifecycle_stage`, `purchase_count`, `total_spent`, `email_fatigue`) alongside static demographic/psychographic attributes.

**Counterfactual tracking:** each event carries `would_have_happened_without_campaign` boolean, enabling incremental uplift measurement vs. simple attribution.

## Database

PostgreSQL with 4 tables: `customers`, `events` (with JSONB `properties`), `campaigns`, `campaign_sends`. Schema is dropped and recreated on every run (`init_schema()` does `DROP TABLE IF EXISTS ... CASCADE`).

Connection configured in `config.py` → `DB_CONFIG` dict (default: localhost:5432, database `customer_sandbox`).
