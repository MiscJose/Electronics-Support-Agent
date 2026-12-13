from langchain.messages import AIMessage, HumanMessage
from langgraph.types import interrupt

from config import MANAGER_PRICE_THRESHOLD
from helper import get_section
from .state import SupportState
from .visible_messages import visible_messages

# choice value -> (final_outcome, label shown to the manager)
CHOICES = {
   "approve": ("return_approved", "Approve the return"),
   "deny": ("return_denied", "Deny the return"),
   "follow_up": ("unresolved", "No return, someone follows up"),
}

def escalation_reason(agent_outcome, item_price):
   if agent_outcome == "unsure":
      return "The agent could not decide."
   if agent_outcome == "return":
      return f"Return recommended, but the item (${item_price}) is over ${MANAGER_PRICE_THRESHOLD}."
   raise ValueError(f"agent_outcome {agent_outcome!r} should not reach manager_review")

def transcript(messages):
   """The customer-facing conversation, in order. Manual text and the model's internal data are left out."""
   return [
      {"speaker": "agent" if m["type"] == "ai" else "customer", "text": m["content"]}
      for m in visible_messages(messages)
      if m["channel"] == "customer"
   ]

def build_review(state, section):
   case = {
      "order_id": state["order_id"],
      "product": state["product_name"],
      "item_price": str(state["item_price"]),
      "return_window": state["return_window"],
      "days_elapsed": state["days_elapsed"],
      "escalated_because": escalation_reason(state["agent_outcome"], state["item_price"]),
      "agent_outcome": state["agent_outcome"],
      "evidence": state["evidence"],
      "customer_reason": state["reason"],
      "cited_section": section,
      "transcript": transcript(state["messages"]),
   }
   cited = f"{section['heading']}" if section else "none"
   question = (
      f"Order {case['order_id']}: {case['product']}, ${case['item_price']}. "
      f"Window {case['return_window']} ({case['days_elapsed']} days since the order).\n"
      f"Why you are asked: {case['escalated_because']}\n"
      f"Customer said: {case['customer_reason']}\n"
      f"Agent recommends: {case['agent_outcome']}. Evidence: {case['evidence']}\n"
      f"Cited manual section: {cited}"
   )
   choices = [{"value": value, "label": label} for value, (_, label) in CHOICES.items()]
   return {"question": question, "additional_kwargs": {"channel": "manager"}, "choices": choices, "case": case}

def manager_review(state: SupportState) -> SupportState:
   payload = build_review(state, get_section(state["cited_section_id"]))
   choice = interrupt(payload)
   # Ask again on a bad value. Raising would leave the thread stuck on the bad answer.
   while choice not in CHOICES:
      choice = interrupt(payload | {"error": f"{choice!r} is not one of {list(CHOICES)}"})
   final_outcome, label = CHOICES[choice]
   messages = [
      AIMessage(payload["question"], additional_kwargs={"channel": "manager"}),
      HumanMessage(label, additional_kwargs={"channel": "manager"}),
   ]
   return {"final_outcome": final_outcome, "decided_by": "manager", "messages": messages}
