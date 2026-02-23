"""
Генерация синтетической популяции клиентов
с коррелированными параметрами.
"""

import numpy as np
from config import (
    NUM_CUSTOMERS, SEGMENTS, AGE_RANGE,
    INCOME_BASE, INCOME_AGE_COEFF, INCOME_NOISE_STD,
    START_DATE, RANDOM_SEED,
)


GEO_REGIONS = ["msk", "spb", "nsk", "ekb", "kzn", "other"]
GEO_WEIGHTS = [0.30, 0.15, 0.08, 0.07, 0.05, 0.35]


def generate_customers(rng: np.random.Generator) -> list[dict]:
    """
    Генерирует NUM_CUSTOMERS клиентов.

    Корреляции:
    - age ↔ income (старше → больше доход, с шумом)
    - age ↔ digital_affinity (моложе → выше digital)
    - income ↔ price_sensitivity (выше доход → ниже чувствительность)
    - segment определяет базовые параметры поведения
    """

    # ── Распределяем по сегментам ─────────────────────
    segment_names = list(SEGMENTS.keys())
    segment_weights = [SEGMENTS[s]["weight"] for s in segment_names]
    segment_assignments = rng.choice(
        segment_names, size=NUM_CUSTOMERS, p=segment_weights
    )

    customers = []

    for i in range(NUM_CUSTOMERS):
        seg_name = segment_assignments[i]
        seg = SEGMENTS[seg_name]

        # ── Демография ────────────────────────────────
        age = int(rng.integers(AGE_RANGE[0], AGE_RANGE[1] + 1))

        # Доход коррелирован с возрастом (пик 35-55, снижение после)
        age_factor = age if age <= 50 else 50 - (age - 50) * 0.5
        income = max(
            10_000,
            INCOME_BASE + INCOME_AGE_COEFF * age_factor
            + rng.normal(0, INCOME_NOISE_STD)
        )

        geo = rng.choice(GEO_REGIONS, p=GEO_WEIGHTS)

        # ── Психографика (из сегмента + шум + корреляции) ─
        def sample_param(key):
            mean, std = seg[key]
            return float(np.clip(rng.normal(mean, std), 0.01, 0.99))

        price_sensitivity = sample_param("price_sensitivity")
        impulsivity = sample_param("impulsivity")
        brand_loyalty = sample_param("brand_loyalty")
        digital_affinity = sample_param("digital_affinity")
        email_responsiveness = sample_param("email_responsiveness")

        # Корреляция: молодые более digital
        age_digital_adj = (45 - age) / 100.0  # молодые +, старые -
        digital_affinity = float(np.clip(
            digital_affinity + age_digital_adj, 0.01, 0.99
        ))

        # Корреляция: высокий доход → менее чувствительны к цене
        if income > 60_000:
            price_sensitivity = float(np.clip(
                price_sensitivity - 0.1, 0.01, 0.99
            ))

        # Корреляция: высокая лояльность → ниже price_sensitivity
        if brand_loyalty > 0.6:
            price_sensitivity = float(np.clip(
                price_sensitivity - 0.05, 0.01, 0.99
            ))

        customers.append({
            "segment": seg_name,
            "age": age,
            "income": round(income, 2),
            "geo_region": geo,
            "price_sensitivity": round(price_sensitivity, 4),
            "impulsivity": round(impulsivity, 4),
            "brand_loyalty": round(brand_loyalty, 4),
            "digital_affinity": round(digital_affinity, 4),
            "email_responsiveness": round(email_responsiveness, 4),
            "lifecycle_stage": "new",
            "created_at": START_DATE,
        })

    print(f"[GEN] Сгенерировано {len(customers)} клиентов.")
    _print_segment_stats(customers)
    return customers


def _print_segment_stats(customers):
    """Выводит сводку по сегментам."""
    from collections import Counter
    seg_counts = Counter(c["segment"] for c in customers)
    print("[GEN] Распределение по сегментам:")
    for seg, cnt in seg_counts.most_common():
        pct = 100 * cnt / len(customers)
        print(f"      {seg:20s}: {cnt:6d} ({pct:.1f}%)")
