from langchain.messages import ToolMessage
from langgraph.types import interrupt

from .state import SupportState

def ask_customer(state: SupportState) -> SupportState:
   # The agent's question is the ask_customer call in its last message.
   calls = [c for c in state["messages"][-1].tool_calls if c["name"] == "ask_customer"]
   if len(calls) != 1:
      raise ValueError(f"expected exactly one ask_customer call, got {len(calls)}")
   call = calls[0]

   additional_kwargs = {"channel": "customer"}
   answer = interrupt({"question": call["args"]["question"], "additional_kwargs": additional_kwargs})

   # The answer goes back to the agent as the tool result for its call.
   update = {"messages": [ToolMessage(answer, tool_call_id=call["id"], additional_kwargs=additional_kwargs)]}
   # The customer's first answer is their own description of the problem.
   if not state.get("reason"):
      update["reason"] = answer.strip()
   return update
