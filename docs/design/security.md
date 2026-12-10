# Security

Diagram: [`security.png`](../diagrams/security.png).

## Request path

Each step can reject the request before the next one runs.

| Step | Check |
|---|---|
| Sign-in | Cognito hosted UI, OAuth 2 with PKCE, email or Google |
| Tokens | Access JWT valid for one hour, rotating refresh token; API keys for scripts |
| ALB + WAF | TLS 1.2+, AWS managed rule sets, rate limit per IP |
| Auth middleware | JWT signature (JWKS), expiry and audience — or a hashed API key |
| Ownership | Every query is filtered by owner or project membership; another user's object returns **404**, never 403, so ids cannot be probed |
| Service | Pydantic validates the input; SQL is parameterised; per-user job quotas apply |

The WebSocket follows the same rules: authenticated on its first frame, ownership-checked on every inbound event. See [realtime.md](realtime.md).

## Data protection

- S3 buckets are private. Files reach the browser only through presigned URLs that expire in 15 minutes. Uploads go straight to S3 through a presigned POST with a size limit.
- RDS sits in a private subnet with no internet route.
- RDS, S3 and backups are encrypted at rest with KMS.
- Secrets live in Secrets Manager and are read through IAM roles; nothing is in code or environment files.
- API keys are stored as SHA-256 hashes and shown once.
- TLS everywhere, including `wss://`.
- CSV exports escape cells that start with `=`, `+`, `-` or `@` (formula injection). See [upload-validation.md](upload-validation.md).

## AI safety

- **Ask AI has no write tools.** It cannot save, start or spend anything.
- **Discovery's write tools only propose.** A proposed step waits for an explicit approval, and the approval is recorded with who and when.
- **Budget cap per Discovery run**, plus a per-user daily token cap.
- **Input guardrail** refuses off-topic requests and prompt-injection attempts before the main model runs.
- **Untrusted text** — PubChem pages, paper chunks, web results — is passed as data and never followed as instructions.
- **Tool context is server-side.** The user id, project and permissions are in the tool context the model cannot see or change.
- **Web search sends query text to a third party** (Tavily or Brave). The agent is instructed not to put a user's unpublished structures into a search query; searches are about public knowledge.
- **Tracing stays in AWS.** The Agents SDK's upload to OpenAI is switched off; traces go to CloudWatch.

## Accountability

- `audit_log` row for every create, update, delete and restore, written in the same transaction as the change. Agent actions are attributed to the agent run.
- Soft delete with a 30-day Trash; account deletion purges everything the user owns and is itself logged.
- CloudWatch alarms on 5xx rates, authentication failures, dead-letter queue depth and spend.

## Least privilege

- The API role can read and write its own S3 prefix, send to its SQS queues, and call Bedrock for Titan embeddings only. The OpenAI key is a Secrets Manager secret readable only by the ECS execution role. Nothing else.
- Each worker type gets only what its job kinds need.
- Containers run as a non-root user.
- Dependencies are pinned and scanned in CI (`pip-audit`, `npm audit`).
