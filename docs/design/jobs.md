# Jobs

Anything slower than about two seconds is a job: batch screening, large upload validation, generation, docking, renders, model training, and Agentic Discovery runs. Diagram: [`job-lifecycle.png`](../diagrams/job-lifecycle.png).

## Where jobs run

| Queue | Workers | Job kinds |
|---|---|---|
| `cpu` | ECS Fargate, scaled on queue depth from 0 | batch screening, validation, generation, reports, Discovery runs |
| `retro` | isolated ECS Fargate worker, scaled on queue depth from 0 | AiZynthFinder retrosynthesis (separate RDKit dependency line) |
| `heavy` | AWS Batch on Spot EC2, scaled to 0 when idle | HQNN training, docking, Blender renders (CPU instance types) |

All run the same codebase as the API (`python -m app.worker`) and call the same services. In Docker, API and workers share Redis-backed queues; in AWS they use SQS. The retrosynthesis worker has a separate image because AiZynthFinder pins an older RDKit line. See [`backend-architecture.png`](../diagrams/backend-architecture.png).

## Lifecycle

```
queued → running → succeeded
                 → failed      (after the 3rd attempt, message goes to the DLQ)
                 → cancelled   (user asked)
```

1. **Create.** The API inserts the `jobs` row (`queued`) and sends the SQS message. The create request carries an idempotency key, so a double-click makes one job.
2. **Claim.** A worker receives the message and runs `UPDATE jobs SET status='running' WHERE id=:id AND status='queued'`. If no row changed, another worker already has it and the message is dropped. SQS delivers at least once; this makes a duplicate delivery harmless.
3. **Run in chunks.** Work is split into chunks (for example, 500 molecules). After each chunk the worker writes progress, sends `NOTIFY`, and saves a checkpoint to S3.
4. **Finish.** Results go to S3, the row becomes `succeeded`, the SQS message is deleted, and the user gets a WebSocket event and an email.

## Failures

| Situation | What happens |
|---|---|
| Worker crashes or a Spot instance is reclaimed | The SQS visibility timeout expires, the message reappears, and another worker resumes from the last checkpoint |
| Same failure three times | `maxReceiveCount = 3` moves the message to the dead-letter queue; the job becomes `failed` with the last error and a Retry button |
| A heartbeat stops (worker hung) | The worker extends the visibility timeout while healthy; a hung worker stops extending it, so the job is retried |
| Bad input in one row | That row is reported and skipped; the job continues |

A CloudWatch alarm fires when the DLQ is not empty.

## Cancellation

The API sets `status = 'cancelled'`. The worker checks the status between chunks and stops cleanly, keeping whatever it already produced. Cancelling a Discovery run also cancels the job its current step started.

## Long jobs and Spot

Spot instances can be reclaimed with two minutes' warning. Training checkpoints every epoch, docking checkpoints every ligand, and renders checkpoint every frame batch, so a reclaim costs minutes of work at most.

## Agentic Discovery runs

A Discovery run is a job whose detail table is `agent_runs`. When one of its steps starts a real job (a screening run, say), the run's step waits for that job's `job.done` before moving on. The run itself holds no worker while it waits; it parks and is resumed by the child job's completion. The same applies while a step waits for approval.

## Cost controls

- Heavy workers scale to zero when the queue is empty.
- Per-user concurrency limits on each queue, so one user cannot occupy every worker.
- Per-user daily limits on paid work (heavy-job minutes, Bedrock tokens, quantum hardware shots).
- Estimated cost is shown before any job is confirmed.
- An AWS Budgets alert is set on day one.
