"""
Конфигурация песочницы.
Все параметры симуляции в одном месте.
"""

# ── PostgreSQL ────────────────────────────────────────────
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "customer_sandbox",
    "user": "postgres",
    "password": "postgres",
}

# ── Популяция ─────────────────────────────────────────────
NUM_CUSTOMERS = 10_000

# Латентные сегменты клиентов (гетерогенность отклика)
# Веса определяют долю каждого сегмента в популяции
SEGMENTS = {
    "price_hunters": {
        "weight": 0.30,
        "price_sensitivity": (0.7, 0.15),   # (mean, std)
        "impulsivity": (0.3, 0.10),
        "brand_loyalty": (0.2, 0.10),
        "digital_affinity": (0.6, 0.20),
        "email_responsiveness": (0.4, 0.15),
    },
    "loyal_regulars": {
        "weight": 0.25,
        "price_sensitivity": (0.3, 0.10),
        "impulsivity": (0.2, 0.10),
        "brand_loyalty": (0.8, 0.10),
        "digital_affinity": (0.5, 0.20),
        "email_responsiveness": (0.5, 0.15),
    },
    "impulse_buyers": {
        "weight": 0.20,
        "price_sensitivity": (0.4, 0.15),
        "impulsivity": (0.8, 0.10),
        "brand_loyalty": (0.3, 0.15),
        "digital_affinity": (0.7, 0.15),
        "email_responsiveness": (0.6, 0.15),
    },
    "window_shoppers": {
        "weight": 0.15,
        "price_sensitivity": (0.5, 0.15),
        "impulsivity": (0.2, 0.10),
        "brand_loyalty": (0.1, 0.10),
        "digital_affinity": (0.8, 0.10),
        "email_responsiveness": (0.3, 0.10),
    },
    "dormant": {
        "weight": 0.10,
        "price_sensitivity": (0.5, 0.20),
        "impulsivity": (0.1, 0.05),
        "brand_loyalty": (0.1, 0.10),
        "digital_affinity": (0.3, 0.20),
        "email_responsiveness": (0.2, 0.10),
    },
}

# Демография (возраст → доход — коррелированы)
AGE_RANGE = (18, 75)
# Коэффициенты для генерации дохода: income = base + age_coeff * age + noise
INCOME_BASE = 20_000
INCOME_AGE_COEFF = 800
INCOME_NOISE_STD = 15_000

# ── Симуляция ─────────────────────────────────────────────
SIMULATION_DAYS = 90
START_DATE = "2025-01-01"

# Средний чек
AVG_ORDER_VALUE = 3_500       # рублей
ORDER_VALUE_STD = 2_000

# ── Воронка (базовые вероятности за день) ─────────────────
# Это базовые значения, модифицируются параметрами агента
FUNNEL = {
    "visit_base_prob": 0.08,        # вероятность визита за день
    "visit_to_product_view": 0.60,  # если зашёл → посмотрел товар
    "product_view_to_cart": 0.15,   # посмотрел → добавил в корзину
    "cart_to_purchase": 0.40,       # корзина → покупка
    "form_submit_prob": 0.02,       # вероятность заявки за визит
}

# ── Временные паттерны ────────────────────────────────────
# Множители по дням недели (пн=0, вс=6)
DAY_OF_WEEK_MULTIPLIERS = [0.9, 0.85, 0.95, 1.0, 1.1, 1.3, 1.2]

# Распределение часов визитов (пики утром и вечером)
# (hour, relative_weight)
HOUR_WEIGHTS = {
    0: 0.05, 1: 0.02, 2: 0.01, 3: 0.01, 4: 0.01, 5: 0.02,
    6: 0.05, 7: 0.10, 8: 0.20, 9: 0.40, 10: 0.60, 11: 0.70,
    12: 0.65, 13: 0.55, 14: 0.50, 15: 0.45, 16: 0.50, 17: 0.60,
    18: 0.80, 19: 0.90, 20: 1.00, 21: 0.85, 22: 0.50, 23: 0.20,
}

# ── Маркетинговые кампании ────────────────────────────────
CAMPAIGNS = [
    {
        "id": "email_welcome_d14",
        "type": "email",
        "start_day": 14,
        "duration_days": 1,
        "target_segments": ["price_hunters", "impulse_buyers"],
        "reach_pct": 0.80,           # % таргетированного сегмента
        "open_rate_base": 0.25,
        "click_rate_base": 0.10,     # от открывших
        "visit_uplift": 0.15,        # прибавка к вероятности визита
        "uplift_decay_days": 7,      # за сколько дней uplift затухает
        "conversion_uplift": 0.05,   # прибавка к cart→purchase
    },
    {
        "id": "promo_discount_d30",
        "type": "discount",
        "start_day": 30,
        "duration_days": 5,
        "target_segments": None,      # все сегменты
        "discount_pct": 0.20,
        "visit_uplift": 0.10,
        "conversion_uplift": 0.10,
    },
]

# ── Жизненный цикл ───────────────────────────────────────
LIFECYCLE = {
    # Через сколько дней без активности клиент переходит в стадию
    "active_to_dormant_days": 21,
    "dormant_to_churned_days": 45,
    # Вероятности действий dormant-клиентов снижаются
    "dormant_activity_multiplier": 0.3,
    "churned_activity_multiplier": 0.05,
}

# ── Email fatigue ─────────────────────────────────────────
FATIGUE = {
    "emails_before_fatigue": 3,      # после N писем начинается усталость
    "fatigue_decay_per_email": 0.15, # снижение open_rate за каждое лишнее
    "max_fatigue": 0.70,             # максимальное снижение
}

# ── Шум (реалистичность) ─────────────────────────────────
NOISE = {
    "bot_traffic_pct": 0.02,         # % событий — боты
    "duplicate_event_pct": 0.005,    # % дублей
    "missing_session_pct": 0.01,     # % событий без session_id
}

# ── Вывод ─────────────────────────────────────────────────
BATCH_INSERT_SIZE = 5_000            # размер батча для INSERT
LOG_EVERY_N_DAYS = 10                # логировать прогресс каждые N дней
RANDOM_SEED = 42
