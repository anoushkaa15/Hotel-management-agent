import json
import re

import dateparser

from config import now, services
from integrations.gemini import generate


def plan(state):
    q = state["text"].strip()
    low = q.lower()
    pending = state.get("pending") or {}
    if pending and low.rstrip(".!") in {
        "yes",
        "confirm",
        "yes please",
        "no",
        "discard",
    }:
        return {"routes": ["booking"], "fields": {"decision": low.rstrip(".!")}}
    raw = generate(
        f"""Hotel concierge planner. Local date {now():%Y-%m-%d %A}. Return JSON only. Include routes (array of info for hotel questions, nearby for places outside hotel, booking for reservations/history). Include all intents. Optional fields: action (book, list, cancel, move), service (one of {list(services)}), date (YYYY-MM-DD), time (24h HH:MM), name (guest), query (place category), near (city only), radius (meters), question (standalone hotel question). Extract only explicit details from current message, use history only to resolve references. Never supply decisions or IDs.""",
        json.dumps({"history": state.get("messages", [])[-4:], "current": q}),
        True,
    )
    try:
        data = json.loads(raw or "{}")
        if not isinstance(data, dict):
            data = {}
    except ValueError:
        data = {}
    routes = data.get("routes")
    routes = (
        {x for x in routes if isinstance(x, str) and x in ("info", "nearby", "booking")}
        if isinstance(routes, list)
        else set()
    )
    f = {
        k: v.strip()
        for k, v in data.items()
        if isinstance(v, str)
        and v.strip()
        and k
        in ("action", "service", "date", "time", "name", "query", "near", "question")
    }
    if f.get("action") not in ("move", "book", "list", "cancel"):
        f.pop("action", None)
    if f.get("service") not in services:
        f.pop("service", None)
    for service, pattern in zip(
        services,
        [
            r"\bspa\b|massage",
            "restaurant|dinner|table",
            "housekeeping|cleaning",
            "airport|transfer",
        ],
    ):
        if re.search(pattern, low):
            f.setdefault("service", service)
    if re.search(
        r"nearby|near the hotel|within |pharmac|attractions|caf[eé]|around here|find restaurants",
        low,
    ):
        routes.add("nearby")
    cat = re.search(
        r"restaurants?|caf[eé]s?|pharmac\w+|(?:tourist )?attractions?|shopping", low
    )
    if cat:
        f.setdefault("query", cat[0])
    radius = re.search(r"(\d+(?:\.\d+)?)\s*(km|m)\b", low)
    f["radius"] = (
        int(min(float(radius[1]), 100000) * (1000 if radius[2] == "km" else 1))
        if radius
        else (data["radius"] if type(data.get("radius")) == int else 2000)
    )
    if re.search(r"\b(cancel|reschedule|move|change|update)\b", low) and not re.search(
        "policy|how (can|do)|fee", low
    ):
        f["action"] = "cancel" if "cancel" in low else "move"
    elif re.search(r"\b(book|reserve|schedule|make a reservation)\b", low):
        f.setdefault("action", "book")
    elif re.search(r"my (bookings|reservations|appointments)|booking history", low):
        f["action"] = "list"
    if "action" in f or (pending and not routes):
        routes.add("booking")
    if re.search(
        r"whether|does the hotel|tell me|what time|is there a spa|policy|how much", low
    ):
        routes.add("info")
    if not routes:
        routes.add("info")
    date = re.search(
        r"\b(today|tomorrow|\d{4}-\d\d-\d\d|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b",
        low,
    )
    if date:
        value = dateparser.parse(
            date[0], settings={"RELATIVE_BASE": now(), "PREFER_DATES_FROM": "future"}
        )
        if value:
            f["date"] = value.date().isoformat()
    time = re.search(r"\b(\d{1,2})(?::(\d\d))?\s*(am|pm)\b|\b(\d\d):(\d\d)\b", low)
    if time:
        h = int(time[1] or time[4])
        if time[3] and 1 <= h <= 12:
            h = h % 12 + 12 * (time[3] == "pm")
        elif time[3]:
            h = 99
        f["time"] = f"{h:02}:{time[2] or time[5] or '00'}"
    name = re.search(
        r"(?:my name is|name is|under the name|i am|i'm) (.+?)(?:[,.!]|$)",
        q,
        re.IGNORECASE,
    )
    if name:
        f["name"] = name[1]
    elif pending.get("missing") == "name" and not any(
        k in f for k in ("date", "time", "action", "service")
    ):
        f["name"] = q
    return {
        "routes": [r for r in ("info", "nearby", "booking") if r in routes],
        "fields": f,
    }
