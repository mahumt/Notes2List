"""Data shapes shared by the vision step, the bot and the exporters."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class Pair(BaseModel):
    target: str = Field(description="The target-language word or phrase: exactly as highlighted, or written by you if filled = 'target'.")
    english: str = Field(description="The English meaning: exactly as highlighted, or written by you if filled = 'english'.")
    grouping: Literal["shape", "order", "proximity"] = Field(
        description="'shape' if a drawn rectangle/circle encloses the pair; 'order' if paired by reading order; "
        "'proximity' if paired by nearness without a shape."
    )
    confidence: float = Field(ge=0, le=1, description="0-1: how sure the pairing and the reading are.")
    note: Optional[str] = Field(default=None, description="Short note if something was unclear.")
    filled: Optional[Literal["target", "english"]] = Field(
        default=None,
        description="Which side YOU wrote because only one side was highlighted; null when both were highlighted.",
    )


class Extraction(BaseModel):
    language: str = Field(description="ISO code of the target language seen in the notes: sv, fr, ar or ru.")
    shapes_found: bool = Field(description="True if any pairing shapes (rectangles, circles) were drawn.")
    pairs: list[Pair]
    warnings: list[str] = Field(default_factory=list, description="Problems the user should check.")
