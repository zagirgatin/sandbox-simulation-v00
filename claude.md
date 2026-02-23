# Customer Behavior Sandbox MVP

E-commerce customer behavior simulation platform. Generates synthetic populations (10K customers), simulates 90 days of activity (purchase funnels, email interactions, lifecycle dynamics), runs marketing campaigns, and stores event data in PostgreSQL for analytics.

## Architecture

- `run.py` — Entry point. Orchestrates: schema init → customer generation → simulation loop → DB writes.
- `config.py` — All parameters: DB connection, segment definitions, funnel probabilities, campaign configs, temporal patterns.
- `customers.py` — Synthetic population generation with correlated demographics (age, income, geography) across 5 segments.
- `simulation.py` — Main 90-day loop. Iterates days × customers, delegates to decision engine and marketing engine.
- `decision_engine.py` — Probabilistic event generation: visits, funnel traversal (page→product→cart→purchase), email interaction, noise injection.
- `marketing.py` — Campaign execution, email fatigue tracking, campaign effect calculations, counterfactual flagging.
- `db.py` — PostgreSQL schema definition and batch insert operations.
- `analytics.sql` — 12 post-simulation analytical queries (funnel, cohort retention, uplift, RFM, etc.).

## Setup and Running

```bash
pip install -r requirements.txt
createdb customer_sandbox
python run.py
```

Dependencies: `numpy`, `psycopg2`. PostgreSQL connection configured in `config.py` (`DB_CONFIG`).

## Code Conventions

- Python 3. No type annotations currently used.
- No test suite or linter configured.
- Documentation and comments are in Russian.
- Agent-based modeling pattern: each customer is independent with individual probabilistic parameters.
- Batch database writes for performance.
