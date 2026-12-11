import os
from typing import Optional, TypedDict

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from database import Order, SessionLocal, Ticket
from schema import TicketCategory, TicketPriority

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


def get_llm():
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not found in .env")
    return ChatGoogleGenerativeAI(
        model="gemini-3.1-flash-lite",
        api_key=api_key,
        temperature=0.2,
    )


class TicketState(TypedDict):
    ticket_id: int
    message: str
    order_id: Optional[int]
    category: Optional[str]
    priority: Optional[str]
    order_info: Optional[dict]
    status: str
    ai_reply: str
    needs_human: bool


class ClassifyOutput(BaseModel):
    category: TicketCategory
    priority: TicketPriority


def classify_ticket(state: TicketState) -> dict:
    structured_llm = get_llm().with_structured_output(ClassifyOutput)
    res: ClassifyOutput = structured_llm.invoke(
        f"Classify this customer support ticket:\n{state['message']}"
    )
    return {
        "category": res.category.value,
        "priority": res.priority.value,
    }


def fetch_db_context(state: TicketState) -> dict:
    if state["order_id"] is None:
        return {"order_info":None}

    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.id == state["order_id"]).first()
        if not order:
            return {"order_info":None}
        return {"order_info": {
                "id": order.id,
                "item_name": order.item_name,
                "amount": order.amount,
                "payment_status": order.payment_status,
                "delivery_status": order.delivery_status,
        }}
    finally:
        db.close()


def route_ticket(state: TicketState) -> str:
    order = state.get("order_info")
    
    if order and order["payment_status"] == "failed_debited" and order["amount"] <= 1000:
        return "auto_resolve"
    
    if state["category"] == "general_query" and state["priority"] != "HIGH":
        return "auto_resolve"

    return "escalate"


def _to_text(content) -> str:
    if isinstance(content, list):
        return " ".join(
            b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"
        ).strip()
    return str(content)


def auto_resolve_node(state: TicketState) -> dict:
    order = state.get("order_info")
    context = f"Order info: {order}" if order else "No order linked."
    response = get_llm().invoke(
        f"Write a short, polite 2-sentence support reply resolving this ticket.\n"
        f"Ticket: {state['message']}\n{context}\n"
        f"Note: If payment was failed_debited, confirm refund has been initiated (3-5 business days)."
    ).content

    return {
        "status": "auto_resolved",
        "ai_reply": _to_text(response),
        "needs_human": False,
    }


def escalate_node(state: TicketState) -> dict:
    order = state.get("order_info")
    context = f"Order info: {order}" if order else "No order linked."
    response = get_llm().invoke(
        f"Write a short 2-sentence internal note for a human support agent explaining why this ticket is escalated.\n"
        f"Ticket: {state['message']}\nCategory: {state['category']}, Priority: {state['priority']}\n{context}"
    ).content

    return {
        "status": "escalated",
        "ai_reply": _to_text(response),
        "needs_human": True,
    }

def build_triage_graph():
    builder = StateGraph(TicketState)

    builder.add_node("classify_ticket", classify_ticket)
    builder.add_node("fetch_db_context", fetch_db_context)
    builder.add_node("auto_resolve", auto_resolve_node)
    builder.add_node("escalate", escalate_node)

    builder.add_edge(START, "classify_ticket")
    builder.add_edge("classify_ticket", "fetch_db_context")
    builder.add_conditional_edges(
        "fetch_db_context",
        route_ticket,
        {"auto_resolve": "auto_resolve", "escalate": "escalate"},
    )
    builder.add_edge("auto_resolve", END)
    builder.add_edge("escalate", END)

    return builder.compile()


triage_graph = build_triage_graph()


def run_triage_agent(ticket_id: int):
    db = SessionLocal()
    try:
        ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            return

        final_state = triage_graph.invoke({
            "ticket_id": ticket.id,
            "message": ticket.message,
            "order_id": ticket.order_id,
            "category": None,
            "priority": "MEDIUM",
            "order_info": None,
            "status": "open",
            "ai_reply": "",
            "needs_human": False,
        })

        ticket.category = final_state["category"]
        ticket.priority = final_state["priority"]
        ticket.status = final_state["status"]
        ticket.ai_reply = final_state["ai_reply"]
        ticket.needs_human = final_state["needs_human"]
        db.commit()
    finally:
        db.close()
