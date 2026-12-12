"""Pydantic v2 data models for parsed GSTINs and taxpayer responses."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class TaxpayerProfile(BaseModel):
    """Public taxpayer registration details mapped from the GST portal JSON."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    gstin: str
    legal_name: str = Field(default="", alias="lgnm")
    trade_name: str = Field(default="", alias="tradeNam")
    status: str = Field(default="", alias="sts")
    taxpayer_type: str = Field(default="", alias="dty")
    constitution: str = Field(default="", alias="ctb")
    registration_date: str = Field(default="", alias="rgdt")
    cancellation_date: str | None = Field(default=None, alias="cxdt")
    principal_address: str = Field(default="", alias="pradr")
    nature_of_business: list[str] = Field(default_factory=list, alias="nba")
    state_jurisdiction: str = Field(default="", alias="stj")
    centre_jurisdiction: str = Field(default="", alias="ctj")
    einvoice_status: str = Field(default="", alias="einvoiceStatus")

    @field_validator(
        "legal_name",
        "trade_name",
        "status",
        "taxpayer_type",
        "constitution",
        "registration_date",
        "state_jurisdiction",
        "centre_jurisdiction",
        "einvoice_status",
        mode="before",
    )
    @classmethod
    def _none_to_empty_str(cls, value: Any) -> str:
        if value is None:
            return ""
        return str(value).strip()

    @field_validator("cancellation_date", mode="before")
    @classmethod
    def _empty_to_none(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("principal_address", mode="before")
    @classmethod
    def _extract_address(cls, value: Any) -> str:
        if isinstance(value, dict):
            return str(value.get("adr") or "").strip()
        if value is None:
            return ""
        return str(value).strip()

    @field_validator("nature_of_business", mode="before")
    @classmethod
    def _normalize_nba(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if item]
        return [str(value).strip()]
