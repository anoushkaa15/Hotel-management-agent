import os
from uuid import uuid4
from datetime import datetime

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from config import services, zone
from database.store import connect, history
from graph.workflow import workflow

st.set_page_config(page_title="The Imperial Garden Delhi · Concierge", page_icon="🌿", layout="wide")
st.markdown(
    """<style>
h1,h2,h3{font-family:Georgia,serif!important;font-weight:400!important}
.block-container{max-width:1120px;padding-top:3rem}
[data-testid="stChatMessage"]{padding:1.15rem;border-radius:18px}
</style>""",
    unsafe_allow_html=True,
)


@st.cache_resource
def resources():
    db = connect()
    return db, workflow(db)


try:
    db, agent = resources()
except (KeyError, ValueError, SQLAlchemyError):
    st.error("Configure MySQL and run python -m database.store before starting.")
    st.stop()
session = st.session_state
session.setdefault("guest", str(uuid4()))
session.setdefault("conversation", {})
state = session.conversation
query = None
with st.sidebar:
    st.caption("The Imperial Garden Delhi   /   NEW DELHI")
    st.title("Guest directory")
    st.caption("Service Hours · Indian Standard Time (IST)")

    for service, (a, b) in services.items():
        opening = datetime.strptime(str(a), "%H").strftime("%I:%M %p").lstrip("0")
        closing = datetime.strptime(str(b), "%H").strftime("%I:%M %p").lstrip("0")

        if st.button(
            f"{service} · {opening} – {closing}",
            width="stretch"
        ):
            query = "Book " + service
    st.divider()
    st.subheader("Explore nearby")
    place = st.selectbox(
        "Looking for",
        ["Restaurants", "Cafes", "Pharmacies", "Tourist attractions", "Shopping"],
    )
    radius = st.slider("Distance in km", 1, 10, 2)
    if st.button("Search the neighborhood", width="stretch"):
        query = f"Find nearby {place} within {radius} km"
    if not os.getenv("FOURSQUARE_API_KEY"):
        st.caption("Live search needs Foursquare access.")
    if st.button("Reset conversation"):
        session.conversation = {}
        st.rerun()
    if not os.getenv("GEMINI_API_KEY"):
        st.caption("Local booking rules and guide excerpts active.")
st.caption("GUEST SERVICES     /     CONNAUGHT PLACE")
st.title("The Imperial Garden Delhi Concierge")
chat, bookings, guide = st.tabs(["Concierge", "My bookings", "Hotel guide"])
with bookings:
    st.caption(
        "Bookings belong to this browser session. Save your confirmation IDs before leaving."
    )
    try:
        rows = history(db, session.guest)
        if not rows:
            st.info("Your appointments will appear here.")
        for row in rows:
            with st.container(border=True):
                st.subheader(row["service"] + " · " + row["status"])
                st.text(f"{row['start']:%A %d %B %Y, %H:%M} · {row['name']}")
                st.code(row["id"], language=None)
                if row["status"] == "Confirmed" and st.button(
                    "Cancel appointment", key=row["id"]
                ):
                    query = "Cancel " + row["id"]
    except SQLAlchemyError:
        st.error(
            "Booking history unavailable. Check MySQL and database initialization."
        )
with guide:
    from pathlib import Path

    st.subheader("Your stay")
    st.markdown(Path("knowledge/guide.md").read_text())
with chat:
    if not state:
        st.subheader("How can we help with your stay?")
        for col, prompt in zip(
            st.columns(3),
            [
                "When is check-in?",
                "Book a spa tomorrow at 5 PM",
                "Find cafes within 2 km",
            ],
        ):
            if col.button(prompt, width="stretch"):
                query = prompt
    for role, message in state.get("messages", []):
        with st.chat_message(role):
            st.text(message)
    p = state.get("pending") or {}
    if p.get("ready"):
        with st.container(border=True):
            st.subheader(p["action"].title() + " · " + p["service"])
            st.text(f"{p['name']} · {p['start']:%d %b %Y at %H:%M} · {zone}")
            a, b = st.columns(2)
            if a.button("Confirm", type="primary", width="stretch"):
                query = "confirm"
            if b.button("Discard", width="stretch"):
                query = "discard"
query = (
    st.chat_input("Ask about your stay or arrange a service…", max_chars=1500) or query
)
if query and query.strip():
    with st.spinner("Checking with the concierge…"):
        try:
            session.conversation = agent.invoke(
                {**state, "guest": session.guest, "text": query.strip()}
            )
        except Exception:  # noqa: BLE001 - isolate external tool failures at the UI boundary
            st.error(
                "I couldn't complete that request. Check your bookings before trying again."
            )
            st.stop()
    st.rerun()
