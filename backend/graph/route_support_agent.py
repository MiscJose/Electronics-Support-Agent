from langchain.messages import AIMessage
from .state import SupportState

def route_support_agent(state: SupportState) -> str:
   """Used after support_agent and after search_manual."""
   if state["agent_outcome"]:
      return "outcome_gate"
   last = state["messages"][-1]
   if isinstance(last, AIMessage) and last.tool_calls:
      # ask_customer or search_manual: the node has the same name as the tool.
      return last.tool_calls[0]["name"]
   # A tool result: manual sections, or what was wrong with the last call.
   return "support_agent"
