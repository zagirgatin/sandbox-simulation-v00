"""
Основная модель симуляции.
Оркестрирует агентов, decision engine, маркетинг и запись событий.
"""

import numpy as np
from datetime import datetime, timedelta

from config import (
    SIMULATION_DAYS, START_DATE, LIFECYCLE, LOG_EVERY_N_DAYS,
    CAMPAIGNS,
)
from decision_engine import DecisionEngine
from marketing import MarketingEngine
from db import insert_events_batch, insert_campaign_sends, insert_campaign


class Simulation:

    def __init__(self, customers: list[dict], rng: np.random.Generator):
        """
        customers: список dict-ов с параметрами + db_id.
        """
        self.customers = customers
        self.rng = rng
        self.engine = DecisionEngine(rng)
        self.marketing = MarketingEngine(rng)
        self.start_date = datetime.fromisoformat(START_DATE)

        # Runtime-состояние клиентов
        for c in self.customers:
            c["last_activity_day"] = -1
            c["lifecycle_stage"] = "new"
            c["purchase_count"] = 0
            c["total_spent"] = 0.0

        # Регистрируем кампании в БД
        for camp in CAMPAIGNS:
            camp_start = self.start_date + timedelta(days=camp["start_day"])
            camp_end = camp_start + timedelta(
                days=camp.get("duration_days", 1)
            )
            insert_campaign({
                **camp,
                "start_date": camp_start.date(),
                "end_date": camp_end.date(),
            })

    def run(self):
        """Главный цикл симуляции: день за днём."""
        total_events = 0

        print(f"\n{'='*60}")
        print(f"  ЗАПУСК СИМУЛЯЦИИ: {SIMULATION_DAYS} дней, "
              f"{len(self.customers)} клиентов")
        print(f"{'='*60}\n")

        for day in range(SIMULATION_DAYS):
            current_date = self.start_date + timedelta(days=day)
            day_events = []

            # ── 1. Маркетинговые кампании дня ─────────
            campaigns_today = self.marketing.get_campaigns_for_day(day)
            for camp in campaigns_today:
                if camp["type"] == "email":
                    sends = self.marketing.execute_email_campaign(
                        camp, self.customers, self.engine, current_date,
                    )
                    insert_campaign_sends(sends)

            # ── 2. Генерация событий для каждого клиента ──
            for cust in self.customers:
                # Активные маркетинговые эффекты для этого клиента
                effects = self.marketing.get_active_effects(cust, day)

                # Генерируем события
                events = self.engine.generate_daily_events(
                    cust, day, current_date, effects,
                )

                if events:
                    # Обновляем состояние клиента
                    cust["last_activity_day"] = day
                    if cust["lifecycle_stage"] in ("new", "dormant"):
                        cust["lifecycle_stage"] = "active"

                    for ev in events:
                        if ev["event_type"] == "purchase":
                            cust["purchase_count"] += 1
                            import json
                            props = json.loads(ev["properties"])
                            cust["total_spent"] += props.get(
                                "order_value", 0
                            )

                    day_events.extend(events)

            # ── 3. Обновление lifecycle ───────────────
            self._update_lifecycle(day)

            # ── 4. Добавляем шум и сохраняем ──────────
            # Фильтруем бот-события (у них customer_id=None) —
            # для MVP не вставляем их, т.к. FK constraint.
            # В реальности — отдельная таблица или nullable FK.
            day_events_with_noise = self.engine.add_noise(
                day_events, current_date
            )
            # Оставляем только события с реальным customer_id
            valid_events = [
                e for e in day_events_with_noise
                if e["customer_id"] is not None
            ]

            if valid_events:
                insert_events_batch(valid_events)
                total_events += len(valid_events)

            # ── 5. Логирование ────────────────────────
            if (day + 1) % LOG_EVERY_N_DAYS == 0 or day == 0:
                stats = self._day_stats(day, valid_events)
                print(
                    f"[SIM] День {day+1:3d}/{SIMULATION_DAYS} "
                    f"({current_date.strftime('%Y-%m-%d')}) | "
                    f"events={len(valid_events):5d} | "
                    f"total={total_events:8d} | "
                    f"active={stats['active']:5d} | "
                    f"dormant={stats['dormant']:5d} | "
                    f"churned={stats['churned']:5d} | "
                    f"purchases_today={stats['purchases']:3d}"
                )

        print(f"\n{'='*60}")
        print(f"  СИМУЛЯЦИЯ ЗАВЕРШЕНА")
        print(f"  Всего событий: {total_events:,}")
        print(f"{'='*60}\n")

        self._print_final_stats()

    def _update_lifecycle(self, current_day: int):
        """Обновляет lifecycle stage на основе давности активности."""
        for cust in self.customers:
            if cust["lifecycle_stage"] == "churned":
                continue

            last = cust["last_activity_day"]
            if last < 0:
                # Ни разу не был активен
                days_inactive = current_day
            else:
                days_inactive = current_day - last

            if days_inactive >= LIFECYCLE["dormant_to_churned_days"]:
                cust["lifecycle_stage"] = "churned"
            elif days_inactive >= LIFECYCLE["active_to_dormant_days"]:
                cust["lifecycle_stage"] = "dormant"

    def _day_stats(self, day: int, events: list[dict]) -> dict:
        """Быстрая статистика за день."""
        from collections import Counter
        stages = Counter(c["lifecycle_stage"] for c in self.customers)
        purchases = sum(1 for e in events if e["event_type"] == "purchase")
        return {
            "active": stages.get("active", 0),
            "dormant": stages.get("dormant", 0),
            "churned": stages.get("churned", 0),
            "new": stages.get("new", 0),
            "purchases": purchases,
        }

    def _print_final_stats(self):
        """Финальная сводка."""
        from collections import Counter

        stages = Counter(c["lifecycle_stage"] for c in self.customers)
        print("Финальный lifecycle:")
        for stage, cnt in stages.most_common():
            print(f"  {stage:12s}: {cnt:6d} ({100*cnt/len(self.customers):.1f}%)")

        buyers = [c for c in self.customers if c["purchase_count"] > 0]
        if buyers:
            avg_purchases = np.mean([c["purchase_count"] for c in buyers])
            avg_spent = np.mean([c["total_spent"] for c in buyers])
            print(f"\nПокупатели: {len(buyers)} ({100*len(buyers)/len(self.customers):.1f}%)")
            print(f"  Средн. покупок: {avg_purchases:.1f}")
            print(f"  Средн. чек (суммарно): {avg_spent:,.0f} руб.")

        # Сводка по сегментам
        print("\nПокупатели по сегментам:")
        segments = set(c["segment"] for c in self.customers)
        for seg in sorted(segments):
            seg_all = [c for c in self.customers if c["segment"] == seg]
            seg_buyers = [c for c in seg_all if c["purchase_count"] > 0]
            conv = 100 * len(seg_buyers) / len(seg_all) if seg_all else 0
            print(f"  {seg:20s}: {len(seg_buyers):5d}/{len(seg_all):5d} ({conv:.1f}%)")
