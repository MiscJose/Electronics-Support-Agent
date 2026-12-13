from .state import SupportState
from langgraph.graph import END, START, StateGraph

from .order_finder import order_finder
from .route_order_finder import route_order_finder
from .end_session import end_session
from .load_context import load_context
from .support_agent import support_agent
from .route_support_agent import route_support_agent
from .ask_customer import ask_customer
from .search_manual import search_manual
from .outcome_gate import outcome_gate
from .route_outcome_gate import route_outcome_gate
from .manager_review import manager_review
from .finalize_support import finalize_support


builder = StateGraph(SupportState)

builder.add_node("order_finder", order_finder)
builder.add_node("end_session", end_session)
builder.add_node("load_context", load_context)
builder.add_node("support_agent", support_agent)
builder.add_node("ask_customer", ask_customer)
builder.add_node("search_manual", search_manual)
builder.add_node("outcome_gate", outcome_gate)
builder.add_node("manager_review", manager_review)
builder.add_node("finalize_support", finalize_support)

builder.add_edge(START, "order_finder")
builder.add_conditional_edges("order_finder", route_order_finder, {"found": "load_context", "not_found": "end_session"})
builder.add_edge("end_session", END)
builder.add_edge("load_context", "support_agent")
# support_agent can also route to itself: its last call was rejected and it gets another try.
builder.add_conditional_edges("support_agent", route_support_agent, ["ask_customer", "search_manual", "support_agent", "outcome_gate"])
builder.add_conditional_edges("search_manual", route_support_agent, ["support_agent", "outcome_gate"])
builder.add_edge("ask_customer", "support_agent")
builder.add_conditional_edges("outcome_gate", route_outcome_gate, {"manager": "manager_review", "finalize": "finalize_support"})
builder.add_edge("manager_review", "finalize_support")
builder.add_edge("finalize_support", END)
