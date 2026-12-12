"""Pydantic v2 data models for parsed GSTINs and taxpayer responses."""

from pydantic import BaseModel, ConfigDict


class ParsedGSTIN(BaseModel):
    """Structured breakdown of a validated 15-character GSTIN."""

    model_config = ConfigDict(frozen=True)

    gstin: str
    state_code: str
    state_name: str
    pan: str
    entity_code: str
    default_char: str
    check_digit: str
