"""Frame schemas for the WebSocket (realtime.md). Inbound frames are validated; unknown or
malformed frames get an `error` event, never a crash."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter, ValidationError


class Auth(BaseModel):
    type: Literal["auth"]
    token: str


class Resume(BaseModel):
    type: Literal["resume"]
    last_event_id: int = 0


class JobSubscribe(BaseModel):
    type: Literal["job.subscribe"]
    job_id: uuid.UUID


class JobCancel(BaseModel):
    type: Literal["job.cancel"]
    job_id: uuid.UUID


class ChatSend(BaseModel):
    type: Literal["chat.send"]
    session_id: uuid.UUID | None = None
    subject: dict[str, Any] | None = None
    text: str = Field(min_length=1, max_length=8000)
    parent_id: uuid.UUID | None = None  # the message this one replies to (the branch being continued)
    edit_of: uuid.UUID | None = None  # editing: a new version beside this message, not a reply to it
    project_id: uuid.UUID | None = None  # a new chat started inside a project; ignored for an existing chat
    agent_mode: Literal["normal", "plan", "auto"] | None = None  # None = plain chat; otherwise the agent, in this permission mode
    approved: list[dict[str, Any]] = Field(default_factory=list, max_length=10)  # actions the user just approved: [{"tool", "args"}], exactly as the card showed them


class ChatEdit(BaseModel):
    type: Literal["chat.edit"]
    message_id: uuid.UUID
    text: str = Field(min_length=1, max_length=8000)


class ChatDelete(BaseModel):
    type: Literal["chat.delete"]
    message_id: uuid.UUID


class ActionConfirm(BaseModel):
    type: Literal["action.confirm"]
    tool_call_id: uuid.UUID


class ActionReject(BaseModel):
    type: Literal["action.reject"]
    tool_call_id: uuid.UUID


class AgentStart(BaseModel):
    type: Literal["agent.start"]
    project_id: uuid.UUID
    goal: str = Field(min_length=3, max_length=4000)
    budget_cents: int = Field(ge=0, le=1_000_000)
    constraint_set_id: uuid.UUID | None = None


class AgentApproveStep(BaseModel):
    type: Literal["agent.approve_step"]
    step_id: uuid.UUID


class AgentApprovePlan(BaseModel):
    type: Literal["agent.approve_plan"]
    run_id: uuid.UUID
    drop_steps: list[int] = Field(default_factory=list)
    budget_cents: int | None = Field(default=None, ge=0, le=1_000_000)


class AgentControl(BaseModel):
    type: Literal["agent.pause", "agent.stop", "agent.resume"]
    run_id: uuid.UUID


class AgentSkip(BaseModel):
    type: Literal["agent.skip_step"]
    run_id: uuid.UUID


class Pong(BaseModel):
    type: Literal["pong"]


Inbound = Annotated[
    Auth | Resume | JobSubscribe | JobCancel | ChatSend | ChatEdit | ChatDelete | ActionConfirm | ActionReject
    | AgentStart | AgentApproveStep | AgentApprovePlan | AgentControl | AgentSkip | Pong,
    Field(discriminator="type"),
]
_adapter: TypeAdapter = TypeAdapter(Inbound)


def parse_inbound(raw: Any) -> BaseModel:
    """Raises ValueError with a short message on any malformed frame."""
    try:
        return _adapter.validate_python(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        raise ValueError(f"bad frame: {first['loc']}: {first['msg']}") from exc
