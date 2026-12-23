"""Request models (validated) and the few response models that are API-specific."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

ID_PATTERN = r"^[A-Za-z0-9_.-]{1,64}$"


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alert_id: str = Field(pattern=ID_PATTERN)


class RunResponse(BaseModel):
    incident_id: str


class InjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fault_id: Optional[str] = Field(default=None, pattern=ID_PATTERN)
    random: bool = False
    split: Optional[str] = Field(default=None, pattern=r"^(dev|holdout)$")
    seed: int = Field(default=0, ge=0, le=2**31 - 1)

    @model_validator(mode="after")
    def _one_of(self):
        if bool(self.fault_id) == bool(self.random):
            raise ValueError("provide exactly one of fault_id or random=true")
        return self


class ClearRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # None (or {}): clear every fault injected through this API process that is still active.
    incident_id: Optional[str] = Field(default=None, pattern=ID_PATTERN)
