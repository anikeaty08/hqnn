# Realtime

Everything live in the UI — agent tokens, Discovery plans and approvals, job progress, edits and deletes in other tabs — travels over **one WebSocket per browser tab**. Nothing polls. Diagram: [`realtime.png`](../diagrams/realtime.png).

## Why WebSocket

The AI needs two-way traffic on one connection: tokens and plans flow out while approvals, edits and stop requests flow in. Server-sent events would cover only the outbound half and force a second channel for the inbound half.

Workers still take jobs from SQS with long polling. That is a queue consumer on the server, not a browser polling for updates.

## Connection

1. The browser opens `wss://api.<domain>/ws`. The ALB upgrades it and routes it to an API task.
2. The first frame must be `auth {token}`. The server verifies the Cognito JWT; anything else first closes the socket.
3. The server pings every 25 seconds. The ALB idle timeout is 60 seconds, so a quiet connection stays open.
4. On disconnect the client reconnects with exponential backoff and sends `resume {last_event_id}`.

## Fan-out across API tasks

There are several API tasks, and a user's socket lives on only one of them. A worker does not know which.

1. The worker writes its progress row, then runs `NOTIFY events, '<payload>'` in the same transaction.
2. Every API task holds a `LISTEN events` connection and receives every notification.
3. Each task forwards the event only to sockets it holds for that `user_id`, and drops it otherwise.

The `NOTIFY` payload carries ids and small numbers only (`user_id`, `job_id`, `pct`), well under Postgres's 8,000-byte limit. Anything larger is read from the database by id.

If traffic outgrows `NOTIFY`, the hub can listen to Redis pub/sub instead. The event format and the client do not change.

## Events

### Browser → API

| Event | Purpose |
|---|---|
| `auth {token}` | First frame; authenticates the socket |
| `chat.send {session_id, subject, text}` | Ask AI, with the subject on screen |
| `chat.edit {message_id, text}` | Edit a message (old text kept as a revision) |
| `chat.delete {message_id}` | Soft-delete a message |
| `action.confirm {tool_call_id}` · `action.reject {tool_call_id}` | Answer a proposed write |
| `agent.start {goal, budget}` | Start Agentic Discovery |
| `agent.approve_step {step_id}` | Pass an approval gate |
| `agent.pause` · `agent.skip_step` · `agent.stop {run_id}` | Control a running campaign |
| `job.subscribe {job_id}` · `job.cancel {job_id}` | Follow or cancel a job |
| `resume {last_event_id}` | After a reconnect |

### API → browser

| Event | Purpose |
|---|---|
| `chat.token {text}` | Streamed as the model writes |
| `chat.tool_call {id, tool, args}` | A tool is running, or waiting for confirmation |
| `chat.done {message_id, citations}` | The answer is complete |
| `chat.message_edited` · `chat.message_deleted` | Keep every open tab in sync |
| `job.progress {job_id, pct}` · `job.done {job_id, result_url}` | Job updates |
| `agent.plan {steps, est_cost}` | A Discovery plan to review |
| `agent.step {n, status, summary}` | A step changed state |
| `agent.approval_needed {step, what, est}` | A gate is waiting |
| `agent.finished {report_url}` | The campaign is done |
| `notify {text}` · `error {code, message}` | General messages |

Every outbound event has a monotonically increasing `event_id` per user.

## Missed events

A phone that sleeps for ten minutes misses events. On `resume {last_event_id}`:

- job and agent events after that id are replayed from `job_events` and `agent_steps`;
- chat state is re-sent from `chat_messages`;
- if the gap is too large, the server sends a `resync` and the client refetches the current state over HTTP.

Because the database is the source of truth and events are only notifications about it, a lost event can never leave the UI permanently wrong.

## Security

- The socket is authenticated on its first frame and re-checked when the JWT expires.
- Every inbound event is checked against ownership — a user cannot subscribe to another user's job by guessing its id.
- Inbound events are rate-limited per connection.
