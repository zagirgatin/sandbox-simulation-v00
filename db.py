"""
Слой работы с PostgreSQL.
Создание схемы, батчевая вставка событий, хелперы.
"""

import psycopg2
from psycopg2.extras import execute_values
from contextlib import contextmanager
from config import DB_CONFIG, BATCH_INSERT_SIZE


@contextmanager
def get_connection():
    """Context manager для подключения к БД."""
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema():
    """Создаёт (или пересоздаёт) таблицы."""
    ddl = """
    DROP TABLE IF EXISTS events CASCADE;
    DROP TABLE IF EXISTS campaign_sends CASCADE;
    DROP TABLE IF EXISTS campaigns CASCADE;
    DROP TABLE IF EXISTS customers CASCADE;

    -- ── Клиенты ──────────────────────────────────────
    CREATE TABLE customers (
        id              SERIAL PRIMARY KEY,
        segment         VARCHAR(30) NOT NULL,
        age             INT NOT NULL,
        income          NUMERIC(12,2) NOT NULL,
        geo_region      VARCHAR(30) NOT NULL,

        -- психографика (0..1)
        price_sensitivity   FLOAT NOT NULL,
        impulsivity         FLOAT NOT NULL,
        brand_loyalty       FLOAT NOT NULL,
        digital_affinity    FLOAT NOT NULL,
        email_responsiveness FLOAT NOT NULL,

        -- состояние
        lifecycle_stage VARCHAR(20) NOT NULL DEFAULT 'new',
        created_at      TIMESTAMP NOT NULL
    );

    CREATE INDEX idx_customers_segment ON customers(segment);
    CREATE INDEX idx_customers_lifecycle ON customers(lifecycle_stage);

    -- ── События ──────────────────────────────────────
    CREATE TABLE events (
        id              BIGSERIAL PRIMARY KEY,
        customer_id     INT NOT NULL REFERENCES customers(id),
        event_type      VARCHAR(30) NOT NULL,
        created_at      TIMESTAMP NOT NULL,
        session_id      VARCHAR(36),
        channel         VARCHAR(20),   -- web, app, email
        campaign_id     VARCHAR(50),
        properties      JSONB,         -- произвольные свойства

        -- для counterfactual анализа
        would_have_happened_without_campaign BOOLEAN DEFAULT TRUE
    );

    CREATE INDEX idx_events_customer ON events(customer_id);
    CREATE INDEX idx_events_type ON events(event_type);
    CREATE INDEX idx_events_time ON events(created_at);
    CREATE INDEX idx_events_campaign ON events(campaign_id)
        WHERE campaign_id IS NOT NULL;

    -- ── Кампании ─────────────────────────────────────
    CREATE TABLE campaigns (
        id              VARCHAR(50) PRIMARY KEY,
        campaign_type   VARCHAR(20) NOT NULL,
        start_date      DATE NOT NULL,
        end_date        DATE,
        config          JSONB
    );

    -- ── Отправки кампаний ────────────────────────────
    CREATE TABLE campaign_sends (
        id              BIGSERIAL PRIMARY KEY,
        campaign_id     VARCHAR(50) NOT NULL REFERENCES campaigns(id),
        customer_id     INT NOT NULL REFERENCES customers(id),
        sent_at         TIMESTAMP NOT NULL,
        opened          BOOLEAN DEFAULT FALSE,
        clicked         BOOLEAN DEFAULT FALSE
    );

    CREATE INDEX idx_sends_campaign ON campaign_sends(campaign_id);
    CREATE INDEX idx_sends_customer ON campaign_sends(customer_id);
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(ddl)
    print("[DB] Схема создана.")


def insert_customers(customers_data: list[dict]) -> list[int]:
    """
    Батчевая вставка клиентов.
    Возвращает список присвоенных id.
    """
    cols = [
        "segment", "age", "income", "geo_region",
        "price_sensitivity", "impulsivity", "brand_loyalty",
        "digital_affinity", "email_responsiveness",
        "lifecycle_stage", "created_at",
    ]
    sql = f"""
        INSERT INTO customers ({', '.join(cols)})
        VALUES %s
        RETURNING id
    """
    template = "(" + ", ".join(["%s"] * len(cols)) + ")"
    rows = [tuple(c[col] for col in cols) for c in customers_data]
    ids = []

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Вставляем батчами
            for i in range(0, len(rows), BATCH_INSERT_SIZE):
                batch = rows[i:i + BATCH_INSERT_SIZE]
                result = execute_values(
                    cur, sql, batch, template=template, fetch=True
                )
                ids.extend([r[0] for r in result])

    print(f"[DB] Вставлено {len(ids)} клиентов.")
    return ids


def insert_events_batch(events: list[dict]):
    """Батчевая вставка событий."""
    if not events:
        return

    cols = [
        "customer_id", "event_type", "created_at", "session_id",
        "channel", "campaign_id", "properties",
        "would_have_happened_without_campaign",
    ]
    sql = f"""
        INSERT INTO events ({', '.join(cols)})
        VALUES %s
    """
    template = "(" + ", ".join(["%s"] * len(cols)) + ")"

    rows = []
    for e in events:
        rows.append(tuple(
            e.get(col) for col in cols
        ))

    with get_connection() as conn:
        with conn.cursor() as cur:
            for i in range(0, len(rows), BATCH_INSERT_SIZE):
                batch = rows[i:i + BATCH_INSERT_SIZE]
                execute_values(cur, sql, batch, template=template)


def insert_campaign(campaign: dict):
    """Вставка записи о кампании."""
    import json
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO campaigns (id, campaign_type, start_date, end_date, config)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (id) DO NOTHING""",
                (
                    campaign["id"],
                    campaign["type"],
                    campaign.get("start_date"),
                    campaign.get("end_date"),
                    json.dumps(campaign),
                )
            )


def insert_campaign_sends(sends: list[dict]):
    """Батчевая вставка отправок кампании."""
    if not sends:
        return

    cols = ["campaign_id", "customer_id", "sent_at", "opened", "clicked"]
    sql = f"INSERT INTO campaign_sends ({', '.join(cols)}) VALUES %s"
    template = "(" + ", ".join(["%s"] * len(cols)) + ")"
    rows = [tuple(s[col] for col in cols) for s in sends]

    with get_connection() as conn:
        with conn.cursor() as cur:
            for i in range(0, len(rows), BATCH_INSERT_SIZE):
                batch = rows[i:i + BATCH_INSERT_SIZE]
                execute_values(cur, sql, batch, template=template)


def get_event_summary():
    """Быстрая сводка по событиям."""
    sql = """
        SELECT event_type, COUNT(*) as cnt,
               COUNT(DISTINCT customer_id) as unique_customers
        FROM events
        GROUP BY event_type
        ORDER BY cnt DESC
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()


def get_daily_stats():
    """Дневная статистика."""
    sql = """
        SELECT DATE(created_at) as day,
               COUNT(*) as events,
               COUNT(DISTINCT customer_id) as dau,
               COUNT(*) FILTER (WHERE event_type = 'purchase') as purchases
        FROM events
        GROUP BY DATE(created_at)
        ORDER BY day
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()
