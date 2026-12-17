from datetime import datetime

from sqlalchemy.orm import Session

from config import services, zone
from database.store import check, commit, history


def describe(p):
    return f"{p['service']} · {p['start']:%a %d %b %Y, %H:%M} ({zone}) · {p['name']}"


def handle(db, state):
    p = dict(state.get("pending") or {})
    f = state["fields"]
    guest = state["guest"]
    decision = f.get("decision")
    if decision in ("no", "discard"):
        return "Request discarded. Your bookings are unchanged.", None
    if decision and p.get("ready"):
        ident = commit(db, guest, p)
        return (
            f"{'Cancelled' if p['action'] == 'cancel' else 'Confirmed'} · {describe(p)}\n\nBooking ID · {ident}",
            None,
        )
    rows = history(db, guest)
    action = f.get("action", p.get("action", "book"))
    if action == "list":
        return "\n\n".join(
            f"{r['status']} · {describe(r)} · {r['id']}" for r in rows
        ) or "No bookings in this session.", p
    if action != p.get("action"):
        p = {"action": action}
    p.pop("ready", None)
    p.pop("missing", None)
    if action in ("move", "cancel"):
        candidates = [r for r in rows if r["status"] == "Confirmed"]
        match = next(
            (
                r
                for r in candidates
                if r["id"] in state["text"] or r["id"] == p.get("id")
            ),
            None,
        )
        if not match:
            if not candidates:
                return "No confirmed bookings in this session.", None
            p.update({k: f[k] for k in ("date", "time") if k in f})
            return "Send the booking ID from My bookings.", p
        p.update({k: match[k] for k in ("id", "service", "name", "revision", "start")})
        if action == "move":
            p.setdefault("date", str(match["start"].date()))
            p.setdefault("time", match["start"].strftime("%H:%M"))
    if action != "cancel":
        for k in ("service", "date", "time", "name"):
            if f.get(k):
                p[k] = f[k]
        if rows:
            p["name"] = rows[0]["name"]
        for k, prompt in [
            ("service", "Which service? " + ", ".join(services)),
            ("date", "Which date? Try tomorrow or YYYY-MM-DD."),
            ("time", "What time? Choose a full hour, like 5 PM."),
        ]:
            if k not in p:
                return prompt, p
        try:
            p["start"] = datetime.strptime(
                p["date"] + " " + p["time"], "%Y-%m-%d %H:%M"
            )
        except ValueError:
            return "Please use YYYY-MM-DD and HH:MM.", p
        try:
            with Session(db) as s:
                check(s, p["service"], p["start"])
        except ValueError as e:
            a, b = services[p["service"]]
            return f"{e} Hours · {a}:00–{b}:00.", p
        if not p.get("name") or len(p["name"]) > 80:
            p["missing"] = "name"
            return "What name should I use for your bookings?", p
    p["ready"] = True
    return (
        f"Please confirm · {action} {describe(p)} {p.get('id', '')}\n\nReply confirm or discard.",
        p,
    )
