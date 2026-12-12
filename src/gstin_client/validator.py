"""Offline 15-character GSTIN structure parser and mod-36 check-digit validator."""

import re

from gstin_client.exceptions import InvalidGSTINError
from gstin_client.models import ParsedGSTIN

CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CHAR_TO_VAL = {ch: idx for idx, ch in enumerate(CHARSET)}

# Official GST State / Union Territory codes
STATE_CODES: dict[str, str] = {
    "01": "Jammu and Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "25": "Daman and Diu",
    "26": "Dadra and Nagar Haveli and Daman and Diu",
    "27": "Maharashtra",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman and Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
    "99": "Centre Jurisdiction",
}

# 2-digit state + 10-char PAN (5 letters, 4 digits, 1 letter) + entity + Z + check char
GSTIN_PATTERN = re.compile(
    r"^(?P<state>\d{2})(?P<pan>[A-Z]{5}\d{4}[A-Z])(?P<entity>[1-9A-Z])(?P<default>Z)(?P<check>[0-9A-Z])$"
)


def compute_check_digit(gstin_prefix: str) -> str:
    """Compute the 15th mod-36 check character from the first 14 GSTIN characters."""
    if len(gstin_prefix) != 14:
        raise InvalidGSTINError(
            f"Expected 14 characters for checksum calculation, got {len(gstin_prefix)}."
        )

    total = 0
    for idx, ch in enumerate(gstin_prefix):
        if ch not in CHAR_TO_VAL:
            raise InvalidGSTINError(f"Illegal character {ch!r} at position {idx + 1}.")
        factor = 1 if idx % 2 == 0 else 2
        product = CHAR_TO_VAL[ch] * factor
        quotient, remainder = divmod(product, 36)
        total += quotient + remainder

    check_val = (36 - (total % 36)) % 36
    return CHARSET[check_val]


def validate_gstin(raw_gstin: str) -> ParsedGSTIN:
    """Validate GSTIN format, state code, and mod-36 check digit offline."""
    if not isinstance(raw_gstin, str):
        raise InvalidGSTINError("GSTIN must be a string.")

    normalized = raw_gstin.strip().upper()
    if len(normalized) != 15:
        raise InvalidGSTINError(
            f"GSTIN must be exactly 15 characters long, got {len(normalized)}."
        )

    match = GSTIN_PATTERN.match(normalized)
    if not match:
        raise InvalidGSTINError(
            f"GSTIN {normalized!r} does not match the required 15-character structure."
        )

    state_code = match.group("state")
    if state_code not in STATE_CODES:
        raise InvalidGSTINError(f"Unknown GST state code: {state_code!r}.")

    expected_check = compute_check_digit(normalized[:14])
    actual_check = match.group("check")
    if actual_check != expected_check:
        raise InvalidGSTINError(
            f"Invalid check digit: expected {expected_check!r}, got {actual_check!r}."
        )

    return ParsedGSTIN(
        gstin=normalized,
        state_code=state_code,
        state_name=STATE_CODES[state_code],
        pan=match.group("pan"),
        entity_code=match.group("entity"),
        default_char=match.group("default"),
        check_digit=actual_check,
    )
