"""Input constraints and API response types."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

MAX_TEXT = 3000
MAX_ROWS = 500
MAX_BODY = 2 * 1024 * 1024
Label = Literal["negative", "neutral", "positive"]
Source = Literal["text", "csv"]
LABELS = ("negative", "neutral", "positive")
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT)]


class TextInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Text


class Prediction(BaseModel):
    position: int
    text: str
    label: Label
    scores: dict[Label, float]


class RunInfo(BaseModel):
    id: int
    created_at: str
    source: Source
    total: int
    model_version: str
    counts: dict[Label, int]


class RunResult(RunInfo):
    predictions: list[Prediction]
