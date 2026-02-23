#!/usr/bin/env python3
"""
Точка входа: инициализация БД, генерация клиентов, запуск симуляции.
"""

import time
import numpy as np

from config import RANDOM_SEED
from db import init_schema, insert_customers, get_event_summary, get_daily_stats
from customers import generate_customers
from simulation import Simulation


def main():
    t0 = time.time()

    # ── Инициализация ────────────────────────────────
    rng = np.random.default_rng(RANDOM_SEED)

    print("=" * 60)
    print("  CUSTOMER BEHAVIOR SANDBOX MVP")
    print("=" * 60)

    # ── 1. Создание схемы ────────────────────────────
    print("\n[1/4] Создаю схему БД...")
    init_schema()

    # ── 2. Генерация клиентов ────────────────────────
    print("\n[2/4] Генерирую клиентов...")
    customers_data = generate_customers(rng)

    # ── 3. Вставка в БД ──────────────────────────────
    print("\n[3/4] Записываю клиентов в PostgreSQL...")
    db_ids = insert_customers(customers_data)

    # Объединяем: параметры клиента + db_id
    for cust, db_id in zip(customers_data, db_ids):
        cust["db_id"] = db_id

    # ── 4. Запуск симуляции ───────────────────────────
    print("\n[4/4] Запускаю симуляцию...")
    sim = Simulation(customers_data, rng)
    sim.run()

    # ── Итоги ─────────────────────────────────────────
    elapsed = time.time() - t0
    print(f"\nВремя выполнения: {elapsed:.1f} сек.")

    print("\n── Сводка по типам событий ──")
    summary = get_event_summary()
    print(f"{'Тип события':25s} {'Кол-во':>10s} {'Ун. клиентов':>15s}")
    print("-" * 52)
    for event_type, cnt, unique in summary:
        print(f"{event_type:25s} {cnt:10,d} {unique:15,d}")

    print("\n── Дневная динамика (первые и последние 5 дней) ──")
    daily = get_daily_stats()
    if daily:
        print(f"{'Дата':12s} {'События':>10s} {'DAU':>8s} {'Покупки':>10s}")
        print("-" * 42)
        show = daily[:5] + [("...", "...", "...", "...")] + daily[-5:]
        for row in show:
            if row[0] == "...":
                print(f"{'...':^42s}")
            else:
                day, evts, dau, purch = row
                print(f"{str(day):12s} {evts:10,d} {dau:8,d} {purch:10,d}")

    print("\nГотово! Данные в PostgreSQL, можно анализировать.")
    print("Примеры SQL-запросов — в README.md")


if __name__ == "__main__":
    main()
