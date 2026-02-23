"""
Маркетинговый движок.

Управляет кампаниями: таргетинг, отправка, расчёт активных эффектов,
email fatigue.
"""

import numpy as np
from datetime import datetime, timedelta
from config import CAMPAIGNS, FATIGUE


class MarketingEngine:

    def __init__(self, rng: np.random.Generator):
        self.rng = rng
        self.campaigns = {c["id"]: c for c in CAMPAIGNS}

        # Runtime: какие кампании уже отправлены
        # {campaign_id: {customer_id: {sent_day, opened, clicked}}}
        self.send_log: dict[str, dict[int, dict]] = {}

        # Email-счётчик по клиентам (для fatigue)
        self.emails_sent_count: dict[int, int] = {}

    def get_campaigns_for_day(self, day_index: int) -> list[dict]:
        """Возвращает кампании, активные в этот день."""
        active = []
        for cid, camp in self.campaigns.items():
            if camp["type"] == "email" and day_index == camp["start_day"]:
                active.append(camp)
            elif camp["type"] == "discount":
                if camp["start_day"] <= day_index < (
                    camp["start_day"] + camp["duration_days"]
                ):
                    active.append(camp)
        return active

    def execute_email_campaign(
        self,
        campaign: dict,
        customers: list[dict],
        decision_engine,
        current_date: datetime,
    ) -> list[dict]:
        """
        Выполняет email-кампанию: таргетирует, отправляет, записывает результаты.
        Возвращает список send-записей для БД.
        """
        campaign_id = campaign["id"]
        target_segments = campaign.get("target_segments")
        reach_pct = campaign.get("reach_pct", 1.0)

        # Таргетинг
        if target_segments:
            eligible = [
                c for c in customers if c["segment"] in target_segments
            ]
        else:
            eligible = list(customers)

        # Reach: не все получат письмо
        n_send = int(len(eligible) * reach_pct)
        if n_send < len(eligible):
            indices = self.rng.choice(
                len(eligible), size=n_send, replace=False
            )
            recipients = [eligible[i] for i in indices]
        else:
            recipients = eligible

        send_records = []
        self.send_log[campaign_id] = {}

        for cust in recipients:
            cid = cust["db_id"]

            # Считаем fatigue
            n_emails = self.emails_sent_count.get(cid, 0)
            fatigue = 0.0
            if n_emails >= FATIGUE["emails_before_fatigue"]:
                excess = n_emails - FATIGUE["emails_before_fatigue"]
                fatigue = min(
                    excess * FATIGUE["fatigue_decay_per_email"],
                    FATIGUE["max_fatigue"],
                )
            cust["email_fatigue"] = fatigue

            # Отправляем через decision engine
            result = decision_engine.process_email_send(
                cust, campaign, current_date
            )

            self.send_log[campaign_id][cid] = {
                "opened": result["opened"],
                "clicked": result["clicked"],
            }
            self.emails_sent_count[cid] = n_emails + 1

            send_records.append({
                "campaign_id": campaign_id,
                "customer_id": cid,
                "sent_at": current_date.replace(
                    hour=10,
                    minute=int(self.rng.integers(0, 60)),
                ),
                "opened": result["opened"],
                "clicked": result["clicked"],
            })

        # Статистика
        n_opened = sum(1 for r in send_records if r["opened"])
        n_clicked = sum(1 for r in send_records if r["clicked"])
        print(
            f"[MKT] Email '{campaign_id}': "
            f"sent={len(send_records)}, "
            f"opened={n_opened} ({100*n_opened/max(len(send_records),1):.1f}%), "
            f"clicked={n_clicked} ({100*n_clicked/max(len(send_records),1):.1f}%)"
        )

        return send_records

    def get_active_effects(
        self, customer: dict, day_index: int,
    ) -> dict[str, dict]:
        """
        Возвращает dict активных эффектов для клиента на данный день.
        {campaign_id: {visit_uplift, conversion_uplift, discount_pct}}
        """
        effects = {}
        cid = customer["db_id"]

        for camp_id, camp in self.campaigns.items():
            # ── Email-кампании: эффект после отправки ──
            if camp["type"] == "email":
                sends = self.send_log.get(camp_id, {})
                send_info = sends.get(cid)
                if send_info and send_info.get("clicked"):
                    # Эффект действует uplift_decay_days после отправки
                    days_since = day_index - camp["start_day"]
                    decay_days = camp.get("uplift_decay_days", 7)
                    if 0 <= days_since <= decay_days:
                        decay_factor = 1 - (days_since / decay_days)
                        effects[camp_id] = {
                            "visit_uplift": camp["visit_uplift"] * decay_factor,
                            "conversion_uplift": camp["conversion_uplift"] * decay_factor,
                            "discount_pct": 0,
                        }

            # ── Скидочные кампании: эффект в период акции ──
            elif camp["type"] == "discount":
                if camp["start_day"] <= day_index < (
                    camp["start_day"] + camp["duration_days"]
                ):
                    # Таргетинг
                    target_segments = camp.get("target_segments")
                    if target_segments and customer["segment"] not in target_segments:
                        continue
                    effects[camp_id] = {
                        "visit_uplift": camp.get("visit_uplift", 0),
                        "conversion_uplift": camp.get("conversion_uplift", 0),
                        "discount_pct": camp.get("discount_pct", 0),
                    }

        return effects
