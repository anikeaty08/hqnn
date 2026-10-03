# Upload Validation

How a CSV or SDF file goes from the user's disk to a confirmed screening job. Nothing reaches the workers until it has been validated, reported, and accepted by the user.

## Flow

```mermaid
flowchart TD
    A[User picks a CSV / SDF] --> B[API issues a presigned S3 URL]
    B --> C[Browser uploads straight to S3]
    C --> D[API: POST /uploads/:id/complete]
    D --> E{Small file?}
    E -- "≤ 5,000 rows" --> F[Validate inline]
    E -- larger --> G[Validation job on a CPU worker]
    F --> H[Validation report]
    G --> H
    H --> I{User confirms?}
    I -- "run on valid rows" --> J[Create screening job]
    I -- "fix and re-upload" --> A
    J --> K[SQS]
    K --> L[Batch workers]
```

## Why the file goes to S3 first

The browser uploads directly to S3 through a presigned URL (15-minute expiry, size limit in the policy). The API never streams the file body, so a 50 MB upload does not tie up an API task. The API only records the upload and, once the browser reports completion, starts validation from the S3 object.

## The five validation stages

Each stage can stop the pipeline (an **error**) or flag something the user should know (a **warning**). Stages run in order and stop at the first stage that produces a file-level error.

### 1. File validation

| Check | Result if it fails |
|---|---|
| Size ≤ 50 MB | Error, before upload (presign policy) |
| Extension is `.csv`, `.tsv`, `.sdf`, `.smi` | Error |
| Content matches the extension (sniff the first bytes, not just the name) | Error |
| Text decodes as UTF-8 (fallback: UTF-8 with BOM, Latin-1 with a warning) | Error if none work |
| Not empty | Error |

### 2. Schema validation

| Check | Result if it fails |
|---|---|
| A header row exists | Error |
| A SMILES column can be found (named `smiles`, `SMILES`, `canonical_smiles`, … or chosen by the user) | Ask the user to pick a column |
| An ID column, if present, has unique values | Warning, IDs are generated |
| Row count ≤ 100,000 per upload | Error with the limit stated |
| Optional columns (name, label, measured values) are typed | Warning per bad cell |

### 3. CSV parsing

- Delimiter detected (comma, semicolon, tab) rather than assumed.
- Quoted fields and embedded newlines handled by a real CSV parser, never `split(",")`.
- Ragged rows (wrong number of fields) are reported with their row number.
- SDF files are parsed molecule by molecule, so one broken record does not lose the rest.

### 4. Data-quality checks

| Check | Result |
|---|---|
| Empty SMILES cell | Row skipped, reported |
| Exact duplicate rows | Collapsed, reported |
| Same molecule written two ways (same InChIKey after standardisation) | Collapsed, both row numbers kept |
| Cells starting with `=`, `+`, `-`, `@` | Stored as text, escaped on every export (CSV formula injection) |

### 5. RDKit molecule validation

Every SMILES is parsed and standardised:

1. `Chem.MolFromSmiles` — unparseable rows are **errors** with RDKit's reason.
2. Standardise: strip salts and solvents, keep the largest fragment, neutralise charges, canonical tautomer.
3. Compute the InChIKey — this is the key the molecule is stored under (see [data-model.md](data-model.md)).

Then sanity checks that are **warnings**, not errors, because the user may mean it:

| Check | Why |
|---|---|
| Elements outside the organic subset (metals, etc.) | Most models are trained on organic molecules; predictions are less reliable |
| Molecular weight > 1,000 Da | Outside the usual small-molecule range |
| More than 100 heavy atoms | Slow to dock, unusual for a drug |
| Mixture left after salt stripping | Only the largest fragment is used |

## The validation report

```
example_library.csv — 5,000 rows

  4,812  valid
    143  warnings   (metals: 38 · MW > 1,000: 61 · mixtures: 44)
     45  errors     (unparseable SMILES: 39 · empty: 6)
     31  duplicates collapsed

  [Download issues as CSV]   [Fix and re-upload]   [Run on 4,955 molecules]
```

- The issues CSV lists row number, severity, code and message, so the user can fix the source file.
- Warnings are included in the run by default and can be excluded with one checkbox.
- Errors are never run.

## User confirmation and job creation

The run button shows exactly what will happen: how many molecules, which properties, which model, the estimated time and cost. Confirming creates the job with an **idempotency key** (the upload id plus the settings), so a double-click or a retried request creates one job, not two.

The job is a normal `batch_screen` job from here on — see [jobs.md](jobs.md).

## Tables

| Table | Holds |
|---|---|
| `uploads` | id, user_id, project_id, s3_key, filename, size_bytes, sha256, status (`uploaded · validating · validated · failed · consumed`), row counts |
| `upload_issues` | upload_id, row_no, severity (`error · warning`), code, message |

`sha256` lets the platform notice the same file being uploaded twice and offer the previous validation. Raw uploads are deleted from S3 after 30 days; the validated molecules live on in `molecules` and `project_molecules`.

## Realtime

Large validations run as a job and report progress over the WebSocket (`job.progress`) like any other job, so the user watches the row count climb instead of a spinner.
