"""SQS-to-AWS-Batch dispatcher. Kept dependency-light for packaging as a Lambda zip."""

from __future__ import annotations

import json
import logging
import os
import uuid

log = logging.getLogger(__name__)
HEAVY_KINDS = frozenset({"docking", "training", "sweep"})


def dispatch_records(event: dict, batch_client, job_queue: str, job_definition: str) -> dict:
    """Submit each valid heavy job; ask Lambda/SQS to retry only records that failed submission."""
    failures = []
    for record in event.get("Records", []):
        message_id = record.get("messageId", "")
        try:
            body = json.loads(record["body"])
            job_id = str(uuid.UUID(str(body["job_id"])))
            if body.get("kind") not in HEAVY_KINDS:
                raise ValueError("message kind is not eligible for the heavy Batch queue")
            response = batch_client.submit_job(
                jobName=f"hqnn-heavy-{job_id.replace('-', '')}",
                jobQueue=job_queue,
                jobDefinition=job_definition,
                parameters={"JOB_ID": job_id},
                containerOverrides={"environment": [{"name": "JOB_ID", "value": job_id}]},  # the shell command reads $JOB_ID: Batch does not substitute Ref:: inside sh -c
            )
            if not response.get("jobId"):
                raise RuntimeError("AWS Batch did not return a job ID")
        except Exception:
            log.exception("could not dispatch SQS message %s to AWS Batch", message_id)
            failures.append({"itemIdentifier": message_id})
    return {"batchItemFailures": failures}


def lambda_handler(event: dict, _context) -> dict:
    import boto3

    queue = os.environ["AWS_BATCH_JOB_QUEUE"]
    definition = os.environ["AWS_BATCH_JOB_DEFINITION"]
    return dispatch_records(event, boto3.client("batch"), queue, definition)
