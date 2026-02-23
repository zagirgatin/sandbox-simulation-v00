"""
Вероятностный движок принятия решений.

Для каждого клиента на каждый день определяет:
- Будет ли визит
- Воронка: page_view → product_view → add_to_cart → purchase
- Email-каскад: open → click → visit
- Генерация timestamp с реалистичным распределением по часам
"""

import uuid
import json
import numpy as np
from datetime import datetime, timedelta

from config import (
    FUNNEL, DAY_OF_WEEK_MULTIPLIERS, HOUR_WEIGHTS,
    LIFECYCLE, AVG_ORDER_VALUE, ORDER_VALUE_STD,
    NOISE,
)


class DecisionEngine:

    def __init__(self, rng: np.random.Generator):
        self.rng = rng
        # Нормализуем часовые веса для семплинга
        hours = sorted(HOUR_WEIGHTS.keys())
        weights = np.array([HOUR_WEIGHTS[h] for h in hours], dtype=float)
        self._hour_probs = weights / weights.sum()
        self._hours = np.array(hours)

    # ── Основной метод: события за один день для одного клиента ──

    def generate_daily_events(
        self,
        customer: dict,
        day_index: int,
        current_date: datetime,
        active_effects: dict,   # {campaign_id: {visit_uplift, conversion_uplift, ...}}
    ) -> list[dict]:
        """
        Возвращает список событий для клиента за день.
        customer — dict с параметрами клиента + runtime-состоянием.
        """
        events = []
        cid = customer["db_id"]

        # ── Жизненный цикл: модификатор активности ────
        lifecycle_mult = self._lifecycle_multiplier(customer)
        if lifecycle_mult <= 0:
            return events

        # ── Вероятность визита ─────────────────────────
        dow = current_date.weekday()  # 0=пн
        dow_mult = DAY_OF_WEEK_MULTIPLIERS[dow]

        base_visit = FUNNEL["visit_base_prob"]

        # Модификаторы от параметров клиента
        visit_prob = base_visit
        visit_prob *= (0.5 + customer["digital_affinity"])   # digital → чаще
        visit_prob *= dow_mult
        visit_prob *= lifecycle_mult

        # Uplift от активных кампаний
        total_visit_uplift = sum(
            eff.get("visit_uplift", 0) for eff in active_effects.values()
        )
        visit_prob += total_visit_uplift

        visit_prob = min(visit_prob, 0.95)

        # ── Решение: визит? ───────────────────────────
        if self.rng.random() >= visit_prob:
            return events

        session_id = str(uuid.uuid4())
        visit_ts = self._sample_timestamp(current_date)

        # Определяем канал
        channel = self._pick_channel(customer)

        # Определяем, вызван ли визит кампанией
        campaign_driven = total_visit_uplift > 0 and self.rng.random() < (
            total_visit_uplift / max(visit_prob, 0.001)
        )
        campaign_id = None
        counterfactual = True
        if campaign_driven and active_effects:
            campaign_id = list(active_effects.keys())[0]
            counterfactual = False

        # ── page_view (всегда при визите) ─────────────
        events.append(self._make_event(
            cid, "page_view", visit_ts, session_id, channel,
            campaign_id, counterfactual,
            {"page": self.rng.choice(["home", "catalog", "promo", "blog"])},
        ))

        # ── product_view ──────────────────────────────
        pv_prob = FUNNEL["visit_to_product_view"]
        pv_prob *= (0.7 + 0.6 * customer["impulsivity"])

        if self.rng.random() < pv_prob:
            ts = visit_ts + timedelta(seconds=int(self.rng.integers(10, 300)))
            product_id = f"SKU-{self.rng.integers(1, 500):04d}"
            events.append(self._make_event(
                cid, "product_view", ts, session_id, channel,
                campaign_id, counterfactual,
                {"product_id": product_id, "category": self.rng.choice(
                    ["electronics", "clothing", "food", "home", "beauty"]
                )},
            ))

            # ── add_to_cart ───────────────────────────
            cart_prob = FUNNEL["product_view_to_cart"]
            cart_prob *= (0.5 + customer["impulsivity"])
            # Скидка повышает вероятность для price-sensitive
            discount_active = any(
                eff.get("discount_pct", 0) > 0
                for eff in active_effects.values()
            )
            if discount_active:
                cart_prob *= (1 + customer["price_sensitivity"])

            if self.rng.random() < cart_prob:
                ts2 = ts + timedelta(seconds=int(self.rng.integers(5, 120)))
                events.append(self._make_event(
                    cid, "add_to_cart", ts2, session_id, channel,
                    campaign_id, counterfactual,
                    {"product_id": product_id},
                ))

                # ── purchase ──────────────────────────
                purchase_prob = FUNNEL["cart_to_purchase"]
                purchase_prob *= (0.6 + 0.8 * customer["brand_loyalty"])
                purchase_prob *= (1.2 - 0.4 * customer["price_sensitivity"])

                # Conversion uplift от кампаний
                total_conv_uplift = sum(
                    eff.get("conversion_uplift", 0)
                    for eff in active_effects.values()
                )
                purchase_prob += total_conv_uplift
                purchase_prob = min(purchase_prob, 0.95)

                if self.rng.random() < purchase_prob:
                    ts3 = ts2 + timedelta(
                        seconds=int(self.rng.integers(30, 600))
                    )
                    order_value = max(
                        100,
                        self.rng.normal(AVG_ORDER_VALUE, ORDER_VALUE_STD)
                    )
                    if discount_active:
                        discount = max(
                            eff.get("discount_pct", 0)
                            for eff in active_effects.values()
                        )
                        order_value *= (1 - discount)

                    events.append(self._make_event(
                        cid, "purchase", ts3, session_id, channel,
                        campaign_id, counterfactual,
                        {
                            "product_id": product_id,
                            "order_value": round(float(order_value), 2),
                            "discount_applied": discount_active,
                        },
                    ))

        # ── form_submit (заявка) ──────────────────────
        if self.rng.random() < FUNNEL["form_submit_prob"]:
            ts_form = visit_ts + timedelta(
                seconds=int(self.rng.integers(60, 900))
            )
            events.append(self._make_event(
                cid, "form_submit", ts_form, session_id, channel,
                campaign_id, counterfactual,
                {"form_type": self.rng.choice(["feedback", "lead", "support"])},
            ))

        return events

    # ── Email-каскад ──────────────────────────────────

    def process_email_send(
        self, customer: dict, campaign: dict, send_ts: datetime,
    ) -> dict:
        """
        Обрабатывает отправку email.
        Возвращает результат: {opened, clicked}.
        """
        fatigue = customer.get("email_fatigue", 0)
        responsiveness = customer["email_responsiveness"]

        # Open rate: базовый * responsiveness * (1 - fatigue)
        open_rate = campaign["open_rate_base"] * responsiveness * (1 - fatigue)
        opened = self.rng.random() < open_rate

        clicked = False
        if opened:
            click_rate = campaign["click_rate_base"] * (
                0.5 + 0.5 * customer["digital_affinity"]
            )
            clicked = self.rng.random() < click_rate

        return {"opened": opened, "clicked": clicked}

    # ── Вспомогательные методы ────────────────────────

    def _lifecycle_multiplier(self, customer: dict) -> float:
        """Возвращает множитель активности по стадии lifecycle."""
        stage = customer.get("lifecycle_stage", "new")
        if stage in ("new", "active"):
            return 1.0
        elif stage == "dormant":
            return LIFECYCLE["dormant_activity_multiplier"]
        elif stage == "churned":
            return LIFECYCLE["churned_activity_multiplier"]
        return 1.0

    def _sample_timestamp(self, date: datetime) -> datetime:
        """Семплит реалистичный час + минуту + секунду."""
        hour = int(self.rng.choice(self._hours, p=self._hour_probs))
        minute = int(self.rng.integers(0, 60))
        second = int(self.rng.integers(0, 60))
        return date.replace(hour=hour, minute=minute, second=second)

    def _pick_channel(self, customer: dict) -> str:
        """Выбирает канал визита на основе digital_affinity."""
        da = customer["digital_affinity"]
        # Высокая digital_affinity → больше шансов app
        probs = [
            max(0.1, 0.6 - 0.3 * da),   # web
            max(0.1, 0.3 * da + 0.1),    # app
            0.05,                          # email (redirect)
        ]
        total = sum(probs)
        probs = [p / total for p in probs]
        return self.rng.choice(["web", "app", "email"], p=probs)

    def _make_event(
        self, customer_id, event_type, timestamp, session_id,
        channel, campaign_id, counterfactual, props,
    ) -> dict:
        return {
            "customer_id": customer_id,
            "event_type": event_type,
            "created_at": timestamp,
            "session_id": session_id,
            "channel": channel,
            "campaign_id": campaign_id,
            "properties": json.dumps(props, ensure_ascii=False),
            "would_have_happened_without_campaign": counterfactual,
        }

    # ── Добавление шума ──────────────────────────────

    def add_noise(self, events: list[dict], current_date: datetime) -> list[dict]:
        """Добавляет реалистичный шум: боты, дубли, пропуски."""
        noisy = list(events)

        # Бот-трафик
        n_bots = int(len(events) * NOISE["bot_traffic_pct"])
        for _ in range(n_bots):
            ts = self._sample_timestamp(current_date)
            noisy.append({
                "customer_id": None,   # бот — нет реального customer
                "event_type": "page_view",
                "created_at": ts,
                "session_id": str(uuid.uuid4()),
                "channel": "web",
                "campaign_id": None,
                "properties": json.dumps({"bot": True}),
                "would_have_happened_without_campaign": True,
            })

        # Дубли
        n_dupes = int(len(events) * NOISE["duplicate_event_pct"])
        if events and n_dupes > 0:
            dupes = self.rng.choice(len(events), size=min(n_dupes, len(events)))
            for idx in dupes:
                dupe = dict(events[idx])
                dupe["created_at"] = dupe["created_at"] + timedelta(
                    milliseconds=int(self.rng.integers(1, 500))
                )
                noisy.append(dupe)

        # Пропуск session_id
        n_missing = int(len(noisy) * NOISE["missing_session_pct"])
        if n_missing > 0:
            indices = self.rng.choice(
                len(noisy), size=min(n_missing, len(noisy)), replace=False
            )
            for idx in indices:
                noisy[idx]["session_id"] = None

        return noisy
