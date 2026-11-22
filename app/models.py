"""Data model for step records (one lot leaving one process step)."""
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from .config import DEFECTS, MACHINES, PRODUCTS, SHIFTS, STEPS


class RecordIn(BaseModel):
    """A track-out: a lot finished a step on a machine, with its good and rejected units.

    This is what a manufacturing execution system (MES) or a station PC sends.
    """

    lot_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9.\-]{2,31}$")
    product: str | None = Field(None, description="Needed only when the lot is new")
    step: str
    machine: str
    operator: str | None = Field(None, max_length=16, description="Operator badge, e.g. A-07")
    shift: str | None = Field(None, description="A, B or C; defaults to the shift at track-out")
    track_in: datetime | None = Field(None, description="Start of processing; defaults to track_out")
    track_out: datetime | None = Field(None, description="End of processing; defaults to now (UTC)")
    qty_in: int = Field(..., ge=1, le=1_000_000, description="Units that entered the step")
    qty_out: int = Field(..., ge=0, le=1_000_000, description="Good units that left the step")
    rejects: dict[str, int] = Field(default_factory=dict, description="Rejected units per defect code")

    @field_validator("step")
    @classmethod
    def known_step(cls, v: str) -> str:
        if v not in STEPS:
            raise ValueError(f"unknown step '{v}'")
        return v

    @field_validator("product")
    @classmethod
    def known_product(cls, v: str | None) -> str | None:
        if v is not None and v not in PRODUCTS:
            raise ValueError(f"unknown product '{v}'")
        return v

    @field_validator("shift")
    @classmethod
    def known_shift(cls, v: str | None) -> str | None:
        if v is not None and v not in SHIFTS:
            raise ValueError(f"unknown shift '{v}'")
        return v

    @model_validator(mode="after")
    def consistent(self) -> "RecordIn":
        if MACHINES.get(self.machine) != self.step:
            raise ValueError(f"machine '{self.machine}' does not run step '{self.step}'")
        if self.qty_out > self.qty_in:
            raise ValueError("qty_out cannot be larger than qty_in")
        for code, n in self.rejects.items():
            if DEFECTS.get(code, {}).get("step") != self.step:
                raise ValueError(f"defect code '{code}' does not belong to step '{self.step}'")
            if n < 0:
                raise ValueError("reject counts cannot be negative")
        if sum(self.rejects.values()) != self.qty_in - self.qty_out:
            raise ValueError("rejects must add up to qty_in - qty_out")
        if self.track_in and self.track_out and self.track_in > self.track_out:
            raise ValueError("track_in must be before track_out")
        return self


class Record(RecordIn):
    track_out: datetime
