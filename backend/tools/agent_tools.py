"""The three tools the model is offered, and the code that checks and runs them.

The classes are what the model sees: a tool name, a description and the arguments. None of them takes
a product, an order or a price: code reads those from state, so the model cannot choose them.
"""
from langchain.messages import ToolMessage
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from graph.state import AgentOutcome, DenyCategory
from helper import section_in_manual
from tools.search_manual import search_manual


# --- What the model sees ---

class AskCustomer(BaseModel):
    """Say something to the customer and wait for the reply. This is the only way the customer hears from you, so send advice and troubleshooting steps here too, ending with a question."""
    model_config = ConfigDict(title="ask_customer", str_strip_whitespace=True)

    question: str = Field(min_length=1, description="The message the customer will read.")


class SearchManual(BaseModel):
    """Search the manual of the customer's product. Returns up to 3 sections, each with its section_id."""
    model_config = ConfigDict(title="search_manual", str_strip_whitespace=True)

    query: str = Field(min_length=1, description="What to look for in the manual.")


class SubmitOutcome(BaseModel):
    """Finish the case with your recommendation. The store makes the final decision."""
    model_config = ConfigDict(title="submit_outcome", str_strip_whitespace=True)

    outcome: AgentOutcome
    evidence: str | None = Field(None, description="For resolved, return or deny: what the customer said and what the manual says.")
    cited_section_id: int | None = Field(None, description="For resolved, return or deny: a section_id that search_manual returned.")
    deny_category: DenyCategory | None = Field(None, description="For deny only.")
    cause: str | None = Field(None, description="For unsure only: why no other outcome is supported.")

    @model_validator(mode="after")
    def check_fields_for_outcome(self):
        if self.outcome == "unsure":
            needed = ["cause"]
        else:
            needed = ["evidence", "cited_section_id"]
            if self.outcome == "deny":
                needed.append("deny_category")
        missing = [name for name in needed if getattr(self, name) in (None, "")]
        if missing:
            raise ValueError(f"{self.outcome} needs {', '.join(missing)}")
        if self.deny_category and self.outcome in ("resolved", "return"):
            raise ValueError(f"deny_category is only for deny, not {self.outcome}")
        return self


# --- What code does with a call ---

class Rejected(Exception):
    """A tool call the model has to fix. The message is written for the model."""


def reply(call, text):
    """A tool result that holds no manual text: a confirmation, or what was wrong with the call."""
    return ToolMessage(text, tool_call_id=call["id"], name=call["name"])


def unsure(cause):
    """The state fields of an unsure recommendation. The cause is stored in evidence."""
    return {"agent_outcome": "unsure", "evidence": cause, "cited_section_id": None, "deny_category": None}


def parse_args(schema, args):
    try:
        return schema.model_validate(args)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in e['loc']) or schema.model_config['title']}: {e['msg']}"
            for e in error.errors()
        )
        raise Rejected(f"Invalid arguments. {problems}") from None


def run_search(call, product_id):
    """Run one search_manual call. The result has no channel tag, so people never see it."""
    query = parse_args(SearchManual, call["args"]).query
    sections = search_manual(query, product_id)
    text = "\n\n".join(f"[section_id {s['section_id']}] {s['heading']}\n{s['content']}" for s in sections)
    return ToolMessage(
        text or "No manual sections were found for this product.",
        tool_call_id=call["id"],
        name="search_manual",
        # Kept with the message but not sent to the model: the record of what was really returned.
        artifact=[s["section_id"] for s in sections],
    )


def retrieved_section_ids(messages):
    """The section ids search_manual has returned in this conversation."""
    ids = set()
    for message in messages:
        if isinstance(message, ToolMessage) and message.name == "search_manual":
            ids.update(message.artifact or [])
    return ids


def check_outcome(args, messages, product_id):
    """Check a submit_outcome call and return the state fields it sets. Raises Rejected."""
    submitted = parse_args(SubmitOutcome, args)
    if submitted.outcome == "unsure":
        # Nothing rests on a citation here, so none is stored. The cause goes in evidence.
        return unsure(submitted.cause)

    section_id = submitted.cited_section_id
    if section_id not in retrieved_section_ids(messages):
        raise Rejected(f"section_id {section_id} was not returned by search_manual in this conversation. "
                       "Search, then cite a section from the results.")
    if not section_in_manual(section_id, product_id):
        raise Rejected(f"section_id {section_id} is no longer in this product's manual. Search again.")
    return {"agent_outcome": submitted.outcome, "evidence": submitted.evidence,
            "cited_section_id": section_id, "deny_category": submitted.deny_category}
