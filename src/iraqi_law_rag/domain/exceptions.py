class AppError(Exception):
    """Base application error."""


class OptionalDependencyMissingError(AppError):
    """Raised when an optional framework dependency is unavailable."""


class NotFoundError(AppError):
    """Raised when an entity is missing."""

