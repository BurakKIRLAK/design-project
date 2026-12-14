"""Domain exception hierarchy."""


class DomainError(ValueError):
    """Base domain rule violation."""


class ValidationError(DomainError):
    """Invalid field format or range."""


class BoundaryError(DomainError):
    """Floor boundary rule violation."""


class OverlapError(DomainError):
    """Shelf overlap rule violation."""


class DuplicateShelfError(DomainError):
    """Duplicate shelf number in store."""


class DuplicateBarcodeError(DomainError):
    """Duplicate barcode in same store."""


class ShelfNotEmptyError(DomainError):
    """Attempted removal of populated shelf."""


class DuplicateUsernameError(DomainError):
    """Duplicate account username."""


class DuplicateFixtureError(DomainError):
    """Duplicate fixture ID in store."""


class DuplicateTemplateError(DomainError):
    """Duplicate shelf template name."""


class AuthenticationError(DomainError):
    """Invalid or expired credentials."""


class AuthorizationError(DomainError):
    """Insufficient role or ownership."""


class DemoSessionGoneError(DomainError):
    """Unknown or expired demo session."""


class DemoLimitReachedError(DomainError):
    """Demo session edit cap reached."""


class DemoCapacityError(DomainError):
    """Active demo session limit reached."""


class RateLimitError(DomainError):
    """Client IP request limit exceeded."""

    def __init__(self, message: str, retry_after_seconds: int = 1) -> None:
        """Initialize rate limit error."""
        super().__init__(message)
        self.retry_after_seconds = max(1, retry_after_seconds)


class ItemNotFoundError(LookupError):
    """Requested domain entity missing."""
