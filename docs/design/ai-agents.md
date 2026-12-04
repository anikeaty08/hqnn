# AI Agents

Two agents share one wiring. **Ask AI** answers questions about the result on screen. **Agentic Discovery** turns a research goal into a tracked, multi-step campaign. Both are built on the OpenAI Agents SDK.

Diagrams: [`agent-design.png`](../diagrams/agent-design.png), [`agentic-discovery.png`](../diagrams/agentic-discovery.png), [`genai-architecture.png`](../diagrams/genai-architecture.png).

## Why two agents instead of one side panel

A chat panel on every page is generic, disconnected from what the user is doing, and rarely used. The two jobs are genuinely different:

| | Ask AI | Agentic Discovery |
|---|---|---|
| Trigger | "Ask" button on a result | A goal typed into the Discovery section |
| Knows | The subject being viewed | The goal, the budget, the plan so far |
| Lifetime | Seconds | Minutes to hours |
| Tools | Read-only | Read + write |
| Runs as | A streamed request | A background job |
| State lives in | `chat_sessions`, `chat_messages` | `agent_runs`, `agent_steps` |
| Output | `AskAnswer` (text, citations, confidence) | `DiscoveryPlan`, then an AI Research Report |

## Shared wiring

```python
Agent(
    name="Ask" | "Discovery",
    instructions=INSTRUCTIONS[mode],
    model=OPENAI_MODEL,  # OpenAI via the Agents SDK
    model_settings=ModelSettings(temperature=0.2),
    tools=TOOLS[mode],
    input_guardrails=[relevance_and_injection],
    output_guardrails=[citations_present],
    output_type=AskAnswer | DiscoveryPlan,
    hooks=AgentHooks(),
)
```

- **Model.** OpenAI (`OPENAI_MODEL`, key in `OPENAI_API_KEY`, kept in AWS Secrets Manager in production). Tools, memory, guardrails and hooks are model-agnostic.
- **The loop is the SDK's.** We do not hand-write the call-model → run-tools → repeat loop. `max_turns` caps it; `MaxTurnsExceeded` becomes a polite partial answer, not a crash.
- **Typed output.** The UI renders citations and the confidence chip from fields, never by parsing prose.

## Tools

Tools are plain async Python functions decorated with `@function_tool`. The JSON schema comes from type hints and the docstring, so code and schema cannot drift apart. Every tool calls the same service layer as the website, so numbers come from our models, never from the language model.

| Tool | Kind | Ask | Discovery |
|---|---|---|---|
| `predict_properties` | read | ✓ | ✓ |
| `explain_atoms` | read | ✓ | ✓ |
| `similar_drugs` | read | ✓ | ✓ |
| `lookup_pubchem` | read | ✓ | ✓ |
| `search_literature` | read | ✓ | ✓ |
| `search_web` | read | ✓ | ✓ |
| `compare_molecules` | read | ✓ | ✓ |
| `filter_results` | read | | ✓ |
| `start_screening` | write | | ✓ |
| `start_generation` | write | | ✓ |
| `run_docking` | write | | ✓ |
| `start_training` | write | | ✓ |
| `save_to_project` | write | | ✓ |
| `make_report` | write | | ✓ |

`start_training` covers every Quantum Lab backend, not only real hardware — the approval gate fires specifically when the chosen backend is `real_hardware`, a simulator sweep does not need one. Tools that create a result (`start_generation`, `start_screening`) take a `constraint_set_id` the same way the manual UI does — see [constraints.md](constraints.md).

**Ask AI never receives a write tool.** It cannot start, save or spend anything, by construction rather than by instruction.

### The tool context

Each tool receives `RunContextWrapper[AppContext]`. The context carries the user, the project, the database session, the services and the user's WebSocket hub. It is passed to the tools, never shown to the model, so the model cannot be talked into acting as another user.

### Web search

The SDK's built-in hosted `WebSearchTool` is tied to OpenAI's Responses API. For model-independent, citable results `search_web` is our own function tool wrapping a search API (Tavily or Brave). Results come back as sources with URLs and are cited like literature.

## Ask AI

**Context-aware.** The Ask button sends a subject with the question:

```json
{ "type": "chat.send",
  "session_id": "…",
  "subject": { "kind": "molecule", "id": "…" },
  "text": "why is this predicted toxic?" }
```

Subject kinds: `molecule`, `prediction_run`, `job`, `generation_run`, `docking_run`, `training_run`, `model`, `dataset`, `target`, `chart`. The server loads the subject, checks the user may see it, and adds a compact summary to the request. The user never has to describe what they are looking at.

**Result analysis.** The same mechanism answers "compare these two", "what changed between round 3 and round 4?" or "which of these 50 is most worth docking?" — the subject can be a selection, not just one object.

## Agentic Discovery

### 1. Goal → plan

The user writes a goal and sets a budget. The planner returns a `DiscoveryPlan` (its output type) — it does not act yet.

- **Playbooks, not free invention.** The planner composes known-good recipes (screen, optimise, dock, explain, report) and fills in their parameters. Open-ended planners loop and overspend; a planner choosing from recipes is reliable and still feels autonomous.
- Each step carries the tool, its arguments, an estimated time, an estimated cost, and whether it needs approval.
- The plan is shown to the user before anything runs. They can drop a step, change a number, or raise the budget. Approving the plan writes `agent_runs` and `agent_steps` and enqueues the run as a job.

### 2. The step loop

The run is a background job, so it survives a closed tab, a Spot reclaim and a redeploy. The plan is rows in the database, which means **resuming is just "take the first step that is not done"**.

```
take next pending step
  └─ needs approval?  ── yes → status = waiting_approval, push agent.approval_needed, park (costs nothing)
                      ── no  → run it (a tool call, or start a real job and wait for it)
                               record result_ref and actual_cents, push agent.step
  └─ more steps, budget left, still useful?  ── yes → next step
                                             ── no  → write the AI Research Report
```

### 3. Approval gates

A step needs approval when it is slow, paid, or writes to the project:

| Needs approval | Never needs approval |
|---|---|
| Screening above a size threshold | Predicting a handful of molecules |
| Generation runs | Filtering or ranking existing results |
| Docking | Literature and web search |
| Quantum hardware | Explaining or comparing |
| Saving to the project | Writing the report draft |

The approval card states what the step will do, on what, and the estimated cost and time. Approving sets `approved_by` and `approved_at` on the step row. The run resumes on the next worker poll.

### 4. Budget cap

Every step has `est_cents`; every finished step records `actual_cents`; the run keeps `spent_cents`. Before each step the loop checks the remaining budget. Out of budget means the run parks and asks — it never silently keeps spending. Approval gates catch a single big action; the budget catches fifty small ones.

### 5. Stopping conditions

- A step cap per plan.
- A no-progress detector: a step that twice returns nothing useful ends the run with what it has.
- The user can pause, skip a step, or stop the run at any moment; stopping also cancels the running job.

### 6. Workflow tracking

The Discovery page is a live checklist driven by `agent.plan` and `agent.step` events: done steps with their time and cost, the running step with progress, the step waiting for approval, and pending steps. Intermediate results open as soon as they exist, so the user is reading results while the agent is still working.

### 7. AI Research Report

When the run finishes, `make_report` writes a structured report: the goal, the plan as run, what was found, and every number linked to the step and model version that produced it, with literature citations. It is saved as a PDF in the project and is reproducible from the rows behind it.

## Memory

| Layer | Scope | Stored in |
|---|---|---|
| Session | One Ask thread, or one Discovery run | `chat_messages` / `agent_steps`, through a custom `AgentSession` |
| Long-term | Every thread for a user | pgvector rows: facts such as "works on BACE-1" or "prefers oral drugs" |

`AgentSession` implements the SDK's session interface on our own tables, so an edit or delete changes what the next turn sees and a reconnect replays from the database. Long-term facts are recalled by similarity and prepended to the instructions. mem0 can be self-hosted on the same Postgres if we want its fact extraction instead of our own; the agent code does not change.

## Guardrails

- **Input guardrail** — a small, cheap model classifies the request: on-topic? an injection attempt? A tripwire refuses before the main model spends any tokens.
- **Output guardrail** — every number in the answer must trace to a tool result or a citation. A tripwire retries once with a stricter instruction, then refuses.
- **Untrusted text** — PubChem pages, paper chunks and web results are passed as data and quoted as sources, never followed as instructions.

## Hooks, tracing and cost

`AgentHooks` turns lifecycle events into WebSocket events and records:

| Hook | Effect |
|---|---|
| `on_agent_start` | `chat.started` |
| `on_llm_end` | token usage row; per-user daily cap check |
| `on_tool_start` | `chat.tool_call` |
| `on_tool_end` | `chat.tool_result`; `audit_log` row for write tools |
| `on_agent_end` | `chat.done`, persist the message, update long-term memory |

Each run is one trace with a span per model call and tool call, exported to CloudWatch. The SDK's upload to OpenAI is switched off, so no conversation data leaves the AWS account.
