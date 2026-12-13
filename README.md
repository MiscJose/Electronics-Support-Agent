# Electronics Support Agent

A support agent for an electronics store. It looks up an order, troubleshoots with the product's manual and recommends an outcome. Code, or a manager, makes the decision. Built with **LangGraph, FastAPI, PostgreSQL with pgvector, an OpenAI model, React and TypeScript**.

> **Status: in progress.** The agent runs end to end with a real model. Its accuracy has not been measured yet, and only the Bluetooth speaker, the noise-cancelling headphones and the smartwatch have manuals. The AWS deployment, demo video and screenshots further down belong to [version 1](#version-1-e-commerce-return-workflow).

## What it does now

1. Asks for the order ID once. An unknown order ends the session.
2. Loads the item, its price and the **30-day return window**, counted from the order date.
3. The agent asks what is wrong, searches that product's manual, suggests fixes and asks follow-up questions.
4. It recommends one of four outcomes: resolved, return, deny (customer damage) or unsure.
5. **Code checks the recommendation and makes the decision:**
   - A resolved problem closes the case.
   - Customer damage denies the return.
   - A recommended return is denied if the window has closed, approved if the item costs $300 or less, and sent to a manager if it costs more.
   - An unsure case goes to a manager while the window is open. After that it closes as unresolved, and the customer is told someone will follow up.
6. A manager sees the customer's words, the recommendation, the cited manual section and why the case was escalated, then approves the return, denies it, or chooses to follow up.
7. Saves the case to PostgreSQL, keeping the recommendation and the final decision separate.

## The model proposes, code enforces

- The model has three tools: `ask_customer`, `search_manual` and `submit_outcome`. It writes the search query; code chooses whose manual is searched.
- A `resolved`, `return` or `deny` recommendation must cite a section that a search returned in this conversation, from this product's manual. A `deny` must also name the type of damage.
- A call that fails these checks goes back to the model with the reason.
- After 10 model calls without an accepted recommendation, or if the model or the search fails, the case becomes unsure.

Manual sections are embedded and stored with pgvector, and a search returns the three closest. One manual would fit in a prompt; the search is here to practice the pattern.

## Known limits

- The citation check shows that a section was retrieved, not that it supports the recommendation.
- The agent relies on what the customer says. A recommended return on an item of $300 or less, inside the window, is approved without a person looking.
- Three of the six products have no manual yet, so their cases can only end as unsure.

## Workflow graph

```mermaid
flowchart TD
    S([Start]) --> OF["order_finder<br/>(asks for the order ID)"]
    OF -->|found| LC["load_context<br/>(item, price, return window)"]
    OF -->|not found| ES[end_session]
    ES --> E([End])
    LC --> SA["support_agent<br/>(one model call)"]
    SA -->|question| AC["ask_customer<br/>(waits for the answer)"]
    AC --> SA
    SA -->|search| SM["search_manual<br/>(this product's manual)"]
    SM --> SA
    SA -->|rejected call| SA
    SA -->|recommendation or unsure| OG["outcome_gate<br/>(code decides)"]
    SM -->|search failed| OG
    OG -->|decided| FS["finalize_support<br/>(saves the case, messages the customer)"]
    OG -->|manager needed| MR["manager_review<br/>(approve, deny or follow up)"]
    MR --> FS
    FS --> E
```

Every pause for the customer or the manager is saved to PostgreSQL and resumed by the next API call.

## Getting started

You need Docker, Node.js and an OpenAI API key. The chat is sent to OpenAI, so use made-up details.

1. Create a `.env` file in the repository root:

   ```
   POSTGRES_USER=admin
   POSTGRES_PASSWORD=choose-a-password
   POSTGRES_DB=ecommerce_db
   POSTGRES_PORT=5432
   MAIN_PORT=8000
   RESET_SECRET=choose-a-secret
   OPENAI_API_KEY=your-openai-key
   LLM_MODEL=gpt-6-luna
   ```

   Your key needs access to that model and to `text-embedding-3-small`.

2. Start the database and backend. If you ran an earlier version, first run `docker compose down -v`, which erases the old local data.

   ```
   docker compose up --build
   ```

3. In a second terminal, index the manuals. Run this again after any `docker compose down -v`, or when a manual changes.

   ```
   docker compose run --rm backend python index_manuals.py
   ```

   It prints an `index` line for the Bluetooth speaker (17 sections), the smartwatch (19) and the headphones (19), and skips the products that have no manual yet.

4. Start the frontend, then open http://localhost:5173.

   ```
   cd frontend
   npm install
   npm run dev
   ```

### Try it

Type the order ID, then the problem. Refresh the page to start a new conversation.

| Order | Type this problem | If it asks more | Result |
|---|---|---|---|
| 1 (speaker, $129) | It got a bit wet in light rain with the port cover closed. It works fine. Is that a problem? | Yes, that answers my question, thanks. | Resolved |
| 1 | It will not turn on. I never dropped it, got it wet or opened it. I tried another cable and adapter and held power for 10 seconds. | I did all of that, including leaving it plugged in for 30 minutes with a clean dry port. Still no light. No drops, no water, never opened. | Return approved |
| 1 | I dropped it off a table and now it will not turn on. | Yes, it fell about a meter onto a hard floor and stopped working right after. I tried another charger, nothing. | Return denied: physical damage |
| 1 | It works fine, I just changed my mind and want to return it. | Nothing is wrong with it. I only want to return it. | Manager decides |
| 2 (headphones, $349) | The left side has no sound at all. | I checked the balance, tried my laptop and my phone, used the cable too, and restarted them. The left side is still silent. I never dropped them, got them wet, or opened them. | Manager decides: the return is over $300 |
| 3 (smartwatch, $249) | A mall kiosk replaced my screen and now touch does not work. | Yes, it was an independent kiosk, not an authorized service center. Water lock is off and I restarted it. | Return denied: unauthorized repair |
| 4 (earbuds, window closed) | I changed my mind and want to return these. | Nothing is wrong with them. | Unresolved: the window has closed |

Each row gave this result in three runs with `gpt-6-luna`. These are examples, not a measure of accuracy: the model writes its own questions, and a run can differ. Orders 1 to 3 are 10 days old and 4 to 6 are 40 days old, counted from the day the database is created.

## Next

- An evaluation set that measures how often the recommendation is right, including wrong approvals and wrong denials.
- Manuals for the other three products.
- Tracing, automated tests and CI.

---

# Version 1: E-Commerce Return Workflow

Everything below describes version 1. Its code is at the tag `v1-return-workflow` (`git checkout v1-return-workflow`).

A stateful AI workflow that walks a customer through an e-commerce return, applies business rules (return windows, VIP status, dollar thresholds), uses an LLM to classify the customer's free-text reason, and pauses for human manager approval on high-value returns. Built with **LangGraph, FastAPI, PostgreSQL, React and TypeScript**, and deployed on **AWS** (ECS Fargate, RDS, ECR, S3 + CloudFront).

**Live frontend:** https://d28vlix7afqcmm.cloudfront.net
The backend is kept offline between demos to avoid paying for idle infrastructure, so the site shows a friendly "demo backend is asleep" message by default. See the demo video and screenshots below, or [run it locally](#run-it-locally).

## Demo

![Demo of the return workflow](docs/demo.gif)

[▶ Watch the full demo video](https://youtu.be/-e05KG7Jw30)

The video is recorded against the local Docker Compose setup. The same code runs on AWS (see [Deployed on AWS](#deployed-on-aws)).

## What it does

1. Asks the customer for an order ID (up to 3 attempts, then ends the session).
2. Checks the **return window**: 30 days for standard customers, 60 days for VIP customers. Expired returns are denied without asking anything further.
3. Asks for a **return reason** and uses an LLM to classify it as *Changed Mind*, *Defective*, *Incorrect Items Delivered*, or *Other*.
4. **Returns under $150 are approved automatically.** Returns of $150 or more pause the graph and ask a manager to approve or deny, showing the manager the AI's category.
5. Saves the outcome to PostgreSQL and tells the customer the result. The tables panel in the UI refreshes automatically.

## Architecture

```mermaid
flowchart LR
    U[Browser] -->|HTTPS| CF[CloudFront]
    CF --> S3[(S3<br/>static React app<br/>+ config.json)]
    U -->|REST API| API
    subgraph AWS["AWS (us-east-1)"]
        ECR[ECR<br/>container image] -.->|image| API
        API[ECS Fargate<br/>FastAPI + LangGraph] --> DB[(RDS PostgreSQL<br/>business tables +<br/>conversation checkpoints)]
    end
    API -->|classify reason| LLM[OpenAI API]
```

### The workflow graph

```mermaid
flowchart TD
    S([Start]) --> OF["order_finder<br/>(asks customer for order ID)"]
    OF -->|found| EG["eligibility_gate<br/>(checks return window,<br/>asks for reason)"]
    OF -->|retry, under 3 attempts| OF
    OF -->|3 failed attempts| AB[abandon_session]
    AB --> E([End])
    EG -->|eligible| CR["classify_reason<br/>(LLM, constrained output)"]
    EG -->|window expired| FR
    CR --> ESC["escalation_gate<br/>(under $150: auto-approve,<br/>$150 or more: manager decides)"]
    ESC --> FR["finalize_return<br/>(writes to PostgreSQL,<br/>messages the customer)"]
    FR --> E
```

The graph pauses (`interrupt`) at three points: the order ID question, the return reason question, and the manager approval. Each pause is saved to PostgreSQL and resumed by the next API call.

## Tech stack

| Layer | Technology |
|---|---|
| Workflow orchestration | LangGraph (`StateGraph`, conditional routing, interrupts) |
| LLM | OpenAI model through LangChain, with structured output; model name set by environment variable |
| Backend | Python, FastAPI, Uvicorn, Docker |
| Database | PostgreSQL (business tables and LangGraph checkpoints), `psycopg` / `psycopg2` |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4 |
| Cloud | AWS ECS Fargate (Express Mode), RDS, ECR, S3, CloudFront with origin access control, AWS Budgets |
| Local development | Docker Compose |

## Key engineering decisions

- **Human-in-the-loop by design.** High-value returns are not decided by code or by the model. The graph pauses, shows the manager the order and the AI's category, and resumes with the manager's answer. The pending question carries a channel tag so the UI routes it to the right panel (customer or manager).
- **Durable conversation state.** LangGraph checkpoints are stored in the same PostgreSQL database, with one thread per conversation. I tested durability on AWS by stopping the running container in the middle of a conversation: the replacement task resumed the same conversation from where it paused.
- **LLM only where rules can't do the job.** Deadlines and thresholds are plain, testable code. The model's one job is turning a free-text reason into a category. Its output is constrained to four allowed values, and if the call fails the category falls back to *Other*, so an API outage never blocks a return. The category informs the manager, who makes the decision.
- **Runtime configuration for the frontend.** The static site reads the backend address from a `config.json` file at load time instead of baking it into the build. The backend gets a new address each time it is recreated, so re-activating it needs no frontend rebuild.
- **Cost-aware hosting.** Running a load balancer, public IP addresses, containers and a database around the clock is expensive for a demo. The frontend stays live permanently (static hosting is cheap), while the backend is brought up for live demos and torn down afterwards, with budget alerts set as a guardrail.

## Deployed on AWS

The backend was deployed and verified end to end, then torn down. These screenshots are from that deployment.

| | |
|---|---|
| ![App running on CloudFront against the AWS backend](docs/screenshots/aws-app-cloudfront.png) | ![ECS Express service](docs/screenshots/aws-ecs-service.png) |
| The deployed frontend (CloudFront) talking to the deployed backend | The service on ECS Fargate |
| ![RDS PostgreSQL instance](docs/screenshots/aws-rds.png) | ![Image in ECR](docs/screenshots/aws-ecr.png) |
| RDS PostgreSQL | Container image in ECR |

## Run it locally

**Prerequisites:** Docker, Node.js, and an OpenAI API key.

1. Create a `.env` file in the repository root:

   ```
   POSTGRES_USER=admin
   POSTGRES_PASSWORD=choose-a-password
   POSTGRES_DB=ecommerce_db
   POSTGRES_PORT=5432
   MAIN_PORT=8000
   RESET_SECRET=choose-a-secret
   OPENAI_API_KEY=your-openai-key
   LLM_MODEL=gpt-6-luna
   ```

   `LLM_MODEL` can be any OpenAI chat model that supports structured output.

2. Start the database and backend (the database is created and seeded on first start):

   ```
   docker compose up --build
   ```

3. In a second terminal, start the frontend:

   ```
   cd frontend
   npm install
   npm run dev
   ```

4. Open http://localhost:5173.

To start over with fresh seed data, run `docker compose down -v` and then `docker compose up --build`. Seed order dates are relative to when the database is first created.

### Try it

Seeded orders cover each path through the graph. Type the order ID, then the reason. For manager scenarios, type `approved` or `denied` in the same input box when the manager question appears.

| Order | Customer | Total | Age | Try this reason | Expected result |
|---|---|---|---|---|---|
| 3 | Standard | $120 | 10 days | I changed my mind, I don't want it anymore | Approved automatically, category *Changed Mind* |
| 2 | VIP | $89.50 | 40 days | I received the wrong items! | Approved: past the 30-day standard window but inside the 60-day VIP window |
| 6 | Standard | $75 | 40 days | (none asked) | Denied: same age as order 2, but standard window has expired |
| 1 | VIP | $156 | 5 days | The shirt arrived with a hole in it. | Manager approval requested, showing category *Defective* |
| 4 | VIP | $210 | 3 days | It stopped working after two days. | Manager approval requested, category *Defective* |
| 5 | VIP | $102.75 | 90 days | (none asked) | Denied: past even the 60-day VIP window |

Entering three invalid order IDs ends the session. Because the model is not deterministic, an occasional category may differ.

## Project structure

```
backend/     FastAPI app, LangGraph graph (backend/graph), database schema and seed data
frontend/    React + TypeScript + Vite app (chat panels and live database tables)
docker-compose.yml
```

## Future enhancements

- Evaluation set and tracing for the classification step, to measure accuracy over time
- Let model output influence routing (for example, escalating unclear reasons to a manager)
- Retrieval over the return policy for more nuanced decisions
- A separate, authenticated manager interface instead of the shared demo chat
- Itemized returns and prevention of repeat returns for the same order
- Standard HTTP error codes, automated tests, and infrastructure-as-code with CI/CD