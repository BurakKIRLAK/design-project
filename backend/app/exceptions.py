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


class AuthenticationError(DomainError):
    """Invalid or expired credentials."""


class AuthorizationError(DomainError):
    """Insufficient role or ownership."""


class ItemNotFoundError(LookupError):
    """Requested domain entity missing."""
