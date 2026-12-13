import logging
from functools import lru_cache
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain.messages import SystemMessage

from config import AGENT_STEP_LIMIT, LLM_MODEL, MODEL_TIMEOUT_SECONDS
from tools.agent_tools import (AskCustomer, SearchManual, SubmitOutcome, Rejected,
                               check_outcome, parse_args, reply, unsure)
from .state import SupportState

logger = logging.getLogger(__name__)

POLICY_FILE = Path(__file__).parent.parent / "policy" / "return_policy.md"
TOOLS = [AskCustomer, SearchManual, SubmitOutcome]
TOOL_NAMES = {tool.model_config["title"] for tool in TOOLS}

@lru_cache(maxsize=1)
def _model():
   # Built on first use, so importing this module needs no API key.
   if not LLM_MODEL:
      raise RuntimeError("LLM_MODEL is not set")
   model = init_chat_model(LLM_MODEL, timeout=MODEL_TIMEOUT_SECONDS)
   # Always exactly one tool call per turn: the customer only hears the model through ask_customer.
   return model.bind_tools(TOOLS, tool_choice="any", parallel_tool_calls=False)

def system_prompt(state):
   # Built on every call and never stored in messages.
   return (
      POLICY_FILE.read_text(encoding="utf-8")
      + "\n## This case\n\n"
      + f"Product: {state['product_name']}\n"
      + f"Return window: {state['return_window']}\n\n"
      + "The order has been found already. Your first message asks the customer what problem they are having. "
      + "Reply with exactly one tool call each turn."
   )

def handle(response, state):
   """Turn one model reply into a state update."""
   calls = response.tool_calls
   if len(calls) != 1 or response.invalid_tool_calls or calls[0]["name"] not in TOOL_NAMES:
      return unsure("The model's reply was not one usable tool call.")
   call = calls[0]
   # The search_manual node runs searches.
   if call["name"] == "search_manual":
      return {"messages": [response]}
   try:
      if call["name"] == "ask_customer":
         parse_args(AskCustomer, call["args"])
         response.additional_kwargs["channel"] = "customer"
         return {"messages": [response]}
      # submit_outcome. reason is the customer's first answer.
      if not state.get("reason"):
         raise Rejected("The customer has not described the problem yet. Use ask_customer first.")
      outcome = check_outcome(call["args"], state["messages"], state["product_id"])
      return outcome | {"messages": [response, reply(call, "Recommendation recorded.")]}
   except Rejected as error:
      # Every call needs a result. The model reads this one and tries again.
      return {"messages": [response, reply(call, str(error))]}

def support_agent(state: SupportState) -> SupportState:
   """One model call. The router picks the next node from what this returns."""
   # Outside the try: a missing key or model name is a setup mistake and should fail loudly.
   model = _model()
   step = state["step_count"] + 1
   try:
      response = model.invoke([SystemMessage(system_prompt(state))] + state["messages"])
      update = handle(response, state)
   except Exception as error:
      logger.exception("support_agent failed at step %s", step)
      update = unsure(f"The agent step failed ({type(error).__name__}).")
   if "agent_outcome" not in update and step >= AGENT_STEP_LIMIT:
      # Do not ask a question or start a search that nothing will follow.
      update = unsure(f"No recommendation after {AGENT_STEP_LIMIT} model calls.")
   return update | {"step_count": step}
