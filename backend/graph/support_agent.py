import re

from langchain.messages import AIMessage, ToolMessage
from .state import SupportState

# Deterministic stand-in for the model, to prove the graph wiring. M3 replaces it.
FIRST_QUESTION = "What problem are you having with your product?"

# Checked in this order: misuse first, so "I dropped it and now it is dead" is a denial.
RULES = [
   ("dropped", {"agent_outcome": "deny", "deny_category": "physical_damage"}),
   ("rain", {"agent_outcome": "resolved"}),
   ("dead", {"agent_outcome": "return"}),
   ("won't turn on", {"agent_outcome": "return"}),
]

def stub_decision(answer):
   text = answer.lower().replace("’", "'")
   # The stub cites no manual section: M3 requires a real one for resolved, return and deny.
   decision = {"cited_section_id": None, "deny_category": None}
   for keyword, outcome in RULES:
      # Whole words only: "drain" contains "rain".
      if re.search(rf"\b{re.escape(keyword)}\b", text):
         return decision | outcome | {"evidence": f"Stub rule: the answer contains '{keyword}'."}
   return decision | {"agent_outcome": "unsure", "evidence": "Stub rule: no keyword matched."}

def support_agent(state: SupportState) -> SupportState:
   step = state["step_count"] + 1
   # An answer from ask_customer is the last message: decide. Otherwise ask the first question.
   last = state["messages"][-1]
   if isinstance(last, ToolMessage):
      return {"step_count": step} | stub_decision(last.content)
   question = AIMessage(
      FIRST_QUESTION,
      tool_calls=[{"name": "ask_customer", "args": {"question": FIRST_QUESTION}, "id": f"ask_{step}"}],
      additional_kwargs={"channel": "customer"},
   )
   return {"step_count": step, "messages": [question]}
