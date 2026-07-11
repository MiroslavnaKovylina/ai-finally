from __future__ import annotations

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str = Field(examples=["INSUFFICIENT_CASH"])
    message: str = Field(examples=["Not enough cash to complete this trade"])


class ErrorResponse(BaseModel):
    """The shared error envelope returned for every failed request."""

    error: ErrorDetail
