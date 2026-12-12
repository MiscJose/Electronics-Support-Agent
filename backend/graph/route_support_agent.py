from langchain.messages import AIMessage
from .state import SupportState

def route_support_agent(state: SupportState) -> str:
   last = state["messages"][-1]
   return "ask_customer" if isinstance(last, AIMessage) and last.tool_calls else "outcome_gate"
