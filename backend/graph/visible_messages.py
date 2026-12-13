from langchain.messages import AIMessage

# The one place that decides what people see. Used by the API and by the manager's transcript.
# Only messages tagged with one of these channels are candidates: everything else stays inside.
VISIBLE_CHANNELS = {"customer", "manager"}

def visible_text(message):
   """The text a person may see from one message. Empty means nothing is shown."""
   if isinstance(message, AIMessage) and message.tool_calls:
      # A tool call is shown only when it asks the customer something, and then only the question.
      return "".join(c["args"].get("question", "") for c in message.tool_calls if c["name"] == "ask_customer")
   # .text keeps plain text and drops other content blocks, such as the model's reasoning data.
   return str(message.text)

def visible_messages(messages):
   shown = []
   for message in messages:
      channel = message.additional_kwargs.get("channel")
      if channel in VISIBLE_CHANNELS:
         text = visible_text(message)
         if text:
            shown.append({"type": message.type, "content": text, "channel": channel})
   return shown
