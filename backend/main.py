# Standard library
import asyncio
import hmac
import logging
import os
from contextlib import asynccontextmanager
from uuid import uuid4

# Third-party
from fastapi import FastAPI, Request, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import psycopg2
from langchain.messages import AIMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command

# Local
from graph.state import default_support_state
from graph.build_graph import builder
from graph.visible_messages import visible_messages
import index_manuals

load_dotenv()

logger = logging.getLogger(__name__)


class ResumeRequest(BaseModel):
    thread_id: str
    # Also carries the manager's choice. The upper limit is a guess.
    customer_answer: str = Field(min_length=1, max_length=2000)


def build_response(thread_id, result):
    """One response shape for start and resume: visible messages, the pending question (if any), and whether the run is over."""
    messages = result["messages"]
    interrupts = result.get("__interrupt__")
    pending = None
    if interrupts:
        value = interrupts[0].value
        pending = {
            "question": value["question"],
            "channel": value["additional_kwargs"]["channel"],
            "choices": value.get("choices"),
            "error": value.get("error"),
        }
        # The last message can be the tool call that asked this question. The pending question replaces it, so it shows once.
        if messages and isinstance(messages[-1], AIMessage) and messages[-1].tool_calls:
            messages = messages[:-1]
    return {"thread_id": thread_id, "messages": visible_messages(messages), "pending": pending, "complete": pending is None}


async def run_graph(graph, graph_input, thread_id):
    try:
        result = await graph.ainvoke(graph_input, {"configurable": {"thread_id": thread_id}})
    except Exception:
        # Log the details here. The caller gets a generic message.
        logger.exception("graph run failed for thread %s", thread_id)
        raise HTTPException(status_code=500, detail="Something went wrong. Please try again.")
    return build_response(thread_id, result)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_uri = os.getenv("DATABASE_URL")
    async with AsyncPostgresSaver.from_conn_string(db_uri) as checkpointer:
        await checkpointer.setup()
        app.state.graph = builder.compile(checkpointer=checkpointer)
        # A fresh database has no manual sections. Fill them in here, so no extra command is needed.
        try:
            await asyncio.to_thread(index_manuals.main, only_missing=True)
        except Exception:
            # Start anyway. Until the next start, cases for the missing products end as unsure.
            logger.exception("indexing the manuals failed")
        yield

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=['http://localhost:5173', 'https://d28vlix7afqcmm.cloudfront.net'],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def health_check():
    return {"status": "ok"}

@app.post("/returns/start")
async def start_conversation(req: Request):
    thread_id = str(uuid4())
    return await run_graph(req.app.state.graph, default_support_state.copy(), thread_id)

@app.post("/returns/resume")
async def resume_conversation(request: ResumeRequest, req: Request):
    graph = req.app.state.graph
    snapshot = await graph.aget_state({"configurable": {"thread_id": request.thread_id}})
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    # After a question is asked a second time inside one node, `next` can be empty while the interrupt is still pending.
    if not (snapshot.next or snapshot.interrupts):
        raise HTTPException(status_code=409, detail="This conversation is already finished.")
    return await run_graph(graph, Command(resume=request.customer_answer), request.thread_id)

@app.post("/admin/reset-demo")
async def reset_demo(x_reset_secret: str = Header(None)):
    secret = os.getenv("RESET_SECRET")
    # Fail closed: with no secret configured, nobody can reset.
    if not secret or not hmac.compare_digest((x_reset_secret or "").encode(), secret.encode()):
        raise HTTPException(status_code=401, detail="Unauthorized")
    else:
        conn, cur = None, None
        try:
            conn = psycopg2.connect(os.getenv("DATABASE_URL"))
            cur = conn.cursor()

            # Only the cases are cleared. manual_sections is kept: rebuilding it needs the embedding API.
            truncate_query = "TRUNCATE support_cases RESTART IDENTITY;"
            with open("./reset/re_seed.sql", 'r', encoding='utf-8') as f:
                re_seed_query =  f.read()

            cur.execute(truncate_query)
            cur.execute(re_seed_query)
            conn.commit()

            return {"Status": "Reset Complete"}
        
        except psycopg2.Error:
            logger.exception("reset failed")
            raise HTTPException(status_code=500, detail="Reset failed.")
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

@app.get("/admin/tables/")
async def get_table():

    conn, cur = None, None 
    try:
        conn = psycopg2.connect(os.getenv("DATABASE_URL"))
        cur = conn.cursor()

        tables = {}
        for table in ["users", "orders", "order_items", "support_cases"]:
            query = f"select * from {table}"
            cur.execute(query)
            rows = cur.fetchall()

            columns = cur.description
            column_names = [col[0] for col in columns]

            data = []
            for row in rows:
                data.append(dict(zip(column_names, row)))
            tables[table] = data
        return tables
            
    except psycopg2.Error:
        logger.exception("reading tables failed")
        raise HTTPException(status_code=500, detail="Could not read the tables.")
    finally:
        if conn:
            conn.close()
        if cur:
            cur.close()