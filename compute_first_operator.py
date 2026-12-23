"""Сохраняет первого опознанного сотрудника, ответившего в каждом диалоге.

Запуск: python compute_first_operator.py --all
или python compute_first_operator.py --date-from YYYY-MM-DD --date-to YYYY-MM-DD.

Неизвестный автор и общий аккаунт RemozoSupport не приписываются человеку.
Если один диалог содержит несколько тикетов, все tickets.count относятся к
первому ответившему по принятому правилу отчётной атрибуции.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text

from database import engine
from manager_report import SHARED_LABEL, op_identity, short
import resolution_metrics as rm


@dataclass(frozen=True)
class FirstOperator:
    operator_id: str | None
    login: str | None
    at: datetime | None
    message_id: str | None
    message_index: int | None
    status: str


def identify_first_operator(raw: object) -> FirstOperator:
    """Первый опознанный человеческий ответ после первого сообщения клиента."""
    if not isinstance(raw, list):
        return FirstOperator(None, None, None, None, None, "invalid_history")

    messages = []
    for pos, m in enumerate(raw):
        if not isinstance(m, dict):
            continue
        ts = rm._parse_time(m.get("time") if m.get("time") not in (None, "") else m.get("time_unix"))
        if ts is not None:
            messages.append((ts, pos, m))
    messages.sort(key=lambda item: (item[0], item[1]))

    client_key = None
    for ts, pos, m in messages:
        if m.get("direction") != "inbound":
            continue
        if op_identity(m) or rm._group_author_is_support(m.get("text") or ""):
            continue
        client_key = (ts, pos)
        break
    if client_key is None:
        return FirstOperator(None, None, None, None, None, "no_client_message")

    for ts, pos, m in messages:
        if (ts, pos) <= client_key or m.get("operator_is_bot") or m.get("app_sender") == "system":
            continue
        who = op_identity(m)
        if not who or who == SHARED_LABEL:
            continue
        raw_text = (m.get("text") or "").strip()
        if not raw_text or raw_text.startswith("/") or rm._is_system_feed(raw_text):
            continue
        # В групповых ChatApp-чатах ответы сотрудников могут иметь direction=inbound.
        if m.get("direction") != "outbound" and m.get("direction") != "inbound":
            continue
        mid = str(m.get("message_id") or "").strip() or None
        return FirstOperator(who.lower(), short(who).lower(), ts, mid, pos, "attributed")

    return FirstOperator(None, None, None, None, None, "no_identified_operator")


def compute(
    date_from: str | None = None,
    date_to: str | None = None,
    include_recent_updates: bool = False,
) -> Counter:
    if (date_from is None) != (date_to is None):
        raise ValueError("Укажите обе границы периода или ни одной для всех диалогов")
    if include_recent_updates and not date_from:
        raise ValueError("Для окна обновлений нужны границы периода")
    if date_from:
        where = "WHERE d.dialog_date >= :df AND d.dialog_date <= :dt"
        if include_recent_updates:
            # Длинный диалог мог начаться давно, но пополниться сообщениями сегодня.
            where = "WHERE (d.dialog_date >= :df AND d.dialog_date <= :dt) OR " \
                    "(d.updated_at::date >= :df AND d.updated_at::date <= :dt)"
    else:
        where = ""
    params = {"df": date_from, "dt": date_to} if date_from else {}
    select = text(f"SELECT d.id, d.messages_json FROM dialogs d {where} ORDER BY d.id")
    update = text("""
        UPDATE dialogs SET
            first_operator_id = :operator_id,
            first_operator_login = :login,
            first_operator_at = :at,
            first_operator_message_id = :message_id,
            first_operator_message_index = :message_index,
            first_operator_status = :status,
            first_operator_computed_at = now()
        WHERE id = :id
    """)
    counts = Counter()
    with engine.connect() as reader:
        result = reader.execution_options(stream_results=True).execute(select, params)
        while rows := result.fetchmany(500):
            updates = []
            for dialog_id, payload in rows:
                try:
                    raw = json.loads(payload) if payload else None
                except (TypeError, ValueError):
                    raw = None
                first = identify_first_operator(raw)
                counts[first.status] += 1
                updates.append({
                    "id": dialog_id,
                    "operator_id": first.operator_id,
                    "login": first.login,
                    "at": first.at,
                    "message_id": first.message_id,
                    "message_index": first.message_index,
                    "status": first.status,
                })
            with engine.begin() as writer:
                writer.execute(update, updates)
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--all", action="store_true", help="Пересчитать все диалоги")
    ap.add_argument("--date-from", help="YYYY-MM-DD, включительно")
    ap.add_argument("--date-to", help="YYYY-MM-DD, включительно")
    args = ap.parse_args()
    if not args.all and (not args.date_from or not args.date_to):
        ap.error("Нужны --all или обе границы периода")
    if args.all and (args.date_from or args.date_to):
        ap.error("--all нельзя совмещать с границами периода")
    counts = compute(None if args.all else args.date_from, None if args.all else args.date_to)
    print(dict(counts))


if __name__ == "__main__":
    main()
