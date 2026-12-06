import json
import uuid

from app.tools.aws_batch_dispatch import dispatch_records


class FakeBatch:
    def __init__(self, fail_ids=()):
        self.fail_ids = set(fail_ids)
        self.submissions = []

    def submit_job(self, **kwargs):
        self.submissions.append(kwargs)
        if kwargs["parameters"]["JOB_ID"] in self.fail_ids:
            raise RuntimeError("temporary AWS Batch API failure")
        return {"jobId": "batch-job-id"}


def _record(message_id, job_id, kind="training"):
    return {"messageId": message_id, "body": json.dumps({"job_id": str(job_id), "kind": kind})}


def test_dispatch_submits_one_batch_job_per_valid_heavy_message():
    job_id = uuid.uuid4()
    batch = FakeBatch()

    result = dispatch_records({"Records": [_record("sqs-1", job_id)]}, batch, "heavy-q", "heavy-def")

    assert result == {"batchItemFailures": []}
    assert batch.submissions == [{
        "jobName": f"hqnn-heavy-{job_id.hex}",
        "jobQueue": "heavy-q",
        "jobDefinition": "heavy-def",
        "parameters": {"JOB_ID": str(job_id)},
        "containerOverrides": {"environment": [{"name": "JOB_ID", "value": str(job_id)}]},
    }]


def test_dispatch_returns_only_failed_sqs_message_ids_for_retry():
    failed_id, success_id = uuid.uuid4(), uuid.uuid4()
    batch = FakeBatch(fail_ids={str(failed_id)})

    result = dispatch_records(
        {"Records": [_record("failed-sqs-id", failed_id), _record("ok-sqs-id", success_id)]},
        batch,
        "heavy-q",
        "heavy-def",
    )

    assert result == {"batchItemFailures": [{"itemIdentifier": "failed-sqs-id"}]}
    assert len(batch.submissions) == 2


def test_dispatch_rejects_non_heavy_or_malformed_messages_to_the_dlq_path():
    batch = FakeBatch()
    result = dispatch_records({"Records": [
        _record("wrong-kind", uuid.uuid4(), "purge"),
        {"messageId": "bad-json", "body": "{"},
    ]}, batch, "heavy-q", "heavy-def")

    assert result == {"batchItemFailures": [
        {"itemIdentifier": "wrong-kind"},
        {"itemIdentifier": "bad-json"},
    ]}
    assert batch.submissions == []
