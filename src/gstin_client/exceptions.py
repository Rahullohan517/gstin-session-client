"""Custom exception hierarchy for gstin-session-client."""


class GSTINClientError(Exception):
    """Base exception for all gstin-session-client errors."""


class InvalidGSTINError(GSTINClientError):
    """Raised when a GSTIN fails structural or mod-36 checksum validation."""


class InvalidCaptchaError(GSTINClientError):
    """Raised when the portal rejects the submitted CAPTCHA (e.g., SWEB_9000)."""


class TaxpayerNotFoundError(GSTINClientError):
    """Raised when a structurally valid GSTIN is not registered on the portal."""


class PortalError(GSTINClientError):
    """Raised on network timeouts, HTTP 5xx responses, or unexpected portal payloads."""
