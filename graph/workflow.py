from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agents.booking import handle
from agents.supervisor import plan
from integrations.foursquare import search
from rag.index import answer


class State(TypedDict, total=False):
    guest: str
    text: str
    messages: list
    routes: list
    fields: dict
    pending: dict | None
    results: list
    reply: str


def workflow(db):
    graph = StateGraph(State)

    def supervisor(s):
        return {**plan(s), "results": []}

    def route(s):
        return s["routes"][0] if s["routes"] else "response"

    def tool(name):
        def run(s):
            f = s["fields"]
            p = s.get("pending")
            try:
                if name == "info":
                    result = answer(f.get("question", s["text"]))
                elif name == "nearby":
                    result = search(
                        f.get("query", s["text"]), f["radius"], f.get("near")
                    )
                else:
                    result, p = handle(db, s)
            except ValueError as exc:
                result = (
                    str(exc)
                    if name == "booking"
                    else "Check the hotel guide and embedding configuration."
                )
                if name == "booking":
                    p = None
            except Exception:  # noqa: BLE001 - isolate external tool failures at the UI boundary
                result = {
                    "info": "Hotel guide unavailable. Check the index and embedding model.",
                    "booking": "Could not verify the reservation. Check My bookings before retrying.",
                    "nearby": "Live discovery unavailable.",
                }[name]
                if name == "booking":
                    p = None
            return {
                "routes": s["routes"][1:],
                "results": s["results"] + [result],
                "pending": p,
            }

        return run

    def response(s):
        reply = "\n\n".join(s["results"])
        return {
            "reply": reply,
            "messages": s.get("messages", [])
            + [("user", s["text"]), ("assistant", reply)],
        }

    graph.add_node("supervisor", supervisor)
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", route)
    for name in ("info", "nearby", "booking"):
        graph.add_node(name, tool(name))
        graph.add_conditional_edges(name, route)
    graph.add_node("response", response)
    graph.add_edge("response", END)
    return graph.compile()
