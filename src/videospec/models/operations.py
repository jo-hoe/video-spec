"""Discriminated union of all operation types.

New operations are added by appending their model to :data:`Operation`; the
``discriminator="type"`` field selects the correct model during validation.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from videospec.models.resize import ResizeOperation
from videospec.models.storyboard import StoryboardOperation

# Add further operations by extending this union; ``discriminator="type"`` selects the
# correct model during validation.
Operation = Annotated[
    StoryboardOperation | ResizeOperation,
    Field(discriminator="type"),
]
