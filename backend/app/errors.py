"""Domain errors raised by services and turned into HTTP responses by one handler in main.py.

Services stay free of HTTP details, and routes don't need a try/except per call.
"""


class AppError(Exception):
    status_code = 400
    default_detail = "Bad request"
    headers: dict[str, str] | None = None

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.default_detail
        super().__init__(self.detail)


class NotFoundError(AppError):
    # Also used when the thing exists but the user may not see it: a non-member must not be
    # able to tell "this team exists" from "this id is wrong".
    status_code = 404
    default_detail = "Not found"


class ForbiddenError(AppError):
    # Only for users who CAN see the thing but lack the role for this action.
    status_code = 403
    default_detail = "You don't have permission to do this"


class InvalidInputError(AppError):
    # Well-formed request that breaks a business rule, e.g. assigning a task to a non-member.
    status_code = 422
    default_detail = "Invalid input"


class ConflictError(AppError):
    status_code = 409
    default_detail = "Conflict"


class TooManyRequestsError(AppError):
    status_code = 429

    def __init__(self, retry_after: int) -> None:
        """`retry_after`: seconds until the next try is allowed."""
        minutes = -(-retry_after // 60)  # rounded up
        wait = "1 minute" if minutes <= 1 else f"{minutes} minutes"
        super().__init__(f"Too many tries. Please wait {wait} and try again.")
        self.headers = {"Retry-After": str(retry_after)}


class AIUnavailableError(AppError):
    status_code = 503
    default_detail = "AI help is switched off."


class AILimitError(AppError):
    """An AI request over a limit (app/ai/limits.py). Retry-After says when to ask again."""

    status_code = 429

    def __init__(self, detail: str, retry_after: int) -> None:
        super().__init__(detail)
        self.headers = {"Retry-After": str(max(retry_after, 1))}
