from typing import Literal

from pydantic import BaseModel, Field

Label = Literal["OBSERVED", "INFERRED", "AI_ASSESSED"]


def claim(label: Label, text: str, source: str = "") -> dict:
    """Every statement an agent makes carries how it is known."""
    return {"label": label, "text": text, "source": source}


class ReasoningOutput(BaseModel):
    """What the AI Decision & Reasoning Agent must return. Validated strictly."""
    verdict: Literal["likely_orphan", "still_needed", "insufficient_evidence"]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(max_length=1200)
    conflicts: list[str] = Field(default_factory=list, max_length=8)
    missing_evidence: list[str] = Field(default_factory=list, max_length=8)
    next_step: Literal["notify_owner", "request_investigation", "no_action"]


INSUFFICIENT_FALLBACK = ReasoningOutput(
    verdict="insufficient_evidence",
    confidence=0.0,
    rationale="The AI assessment could not be produced or failed validation, so no AI opinion is offered.",
    conflicts=[],
    missing_evidence=["valid AI assessment"],
    next_step="request_investigation",
)


ActionName = Literal["keep", "snooze", "clarify", "approve", "flag_false_positive", "cancel"]
Role = Literal["developer", "platform_admin", "finops", "security", "leadership"]


class ActionRequest(BaseModel):
    action: ActionName
    actor: str = Field(min_length=1, max_length=120)
    role: Role = "developer"
    note: str = Field(default="", max_length=1000)
    snooze_days: int | None = Field(default=None, ge=1, le=90)
    owner: str | None = Field(default=None, max_length=120)
    confirm: bool = False


class ScopeUpdate(BaseModel):
    resource_types: list[Literal["ec2", "rds", "ebs"]] | None = None
    protected_tag_keys: list[str] | None = None
    protected_env_values: list[str] | None = None
    min_age_hours: int | None = Field(default=None, ge=0, le=24 * 90)
    owner_confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    data_sources: list[Literal["live_aws", "demo"]] | None = None
