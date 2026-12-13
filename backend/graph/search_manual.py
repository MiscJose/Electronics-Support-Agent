import logging

from tools.agent_tools import Rejected, reply, run_search, unsure
from .state import SupportState

logger = logging.getLogger(__name__)

def search_manual(state: SupportState) -> SupportState:
   # The agent's query is the search_manual call in its last message.
   call = state["messages"][-1].tool_calls[0]
   try:
      return {"messages": [run_search(call, state["product_id"])]}
   except Rejected as error:
      return {"messages": [reply(call, str(error))]}
   except Exception as error:
      # The embedding API or the database failed. The model cannot fix that.
      logger.exception("search_manual failed")
      return unsure(f"The manual search failed ({type(error).__name__}).") | {"messages": [reply(call, "The search failed.")]}
