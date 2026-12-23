class BusinessRuleError(Exception):
    """Base exception for service-layer business rule violations."""


class AlreadyRegisteredError(BusinessRuleError):
    """Raised when a user already has a registration for an event."""


class EventStartedError(BusinessRuleError):
    """Raised when an operation is not allowed after an event starts."""


class EventCancelledError(BusinessRuleError):
    """Raised when an operation is attempted on a cancelled event."""


class EventNotFoundError(BusinessRuleError):
    """Raised when a requested event does not exist."""


class EventHasRegistrationsError(BusinessRuleError):
    """Raised when an event with registrations cannot be permanently deleted."""


class NotRegisteredError(BusinessRuleError):
    """Raised when a user has no registration to cancel."""


class PermissionDeniedError(BusinessRuleError):
    """Raised when a user is not allowed to perform an operation."""


class CapacityBelowConfirmedError(BusinessRuleError):
    """Raised when capacity would be reduced below confirmed registrations."""


class InvalidEventDataError(BusinessRuleError):
    """Raised when event data violates service-level validation."""


class RegistrationClosedError(BusinessRuleError):
    """Raised when the registration deadline of an event has passed."""


class CheckInError(BusinessRuleError):
    """Raised when attendance cannot be recorded for a registration."""


class FeedbackNotAllowedError(BusinessRuleError):
    """Raised when a user may not leave feedback for an event."""
