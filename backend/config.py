import os

# --- Business rules ---
RETURN_WINDOW_DAYS = 30
# Strictly over this price goes to the manager.
MANAGER_PRICE_THRESHOLD = 300

# --- Models ---
# The chat model's name comes from .env, through Docker Compose.
LLM_MODEL = os.getenv("LLM_MODEL")
EMBEDDING_MODEL = "text-embedding-3-small"
# Must match vector(1536) in backend/db/retrieval.sql. Not overridable.
EMBEDDING_DIMENSIONS = 1536

# --- Agent tuning ---
# One step is one model call. At the limit with no recommendation, the case is unsure.
AGENT_STEP_LIMIT = 10
MODEL_TIMEOUT_SECONDS = 60
SEARCH_TOP_K = 3
