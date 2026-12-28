class MemoraError(Exception):
    """A problem worth telling the visitor about. The message is shown as is."""

    status_code = 500


class BadRequest(MemoraError):
    status_code = 422


class UploadProblem(BadRequest):
    """Something about the file itself."""


class NotFound(MemoraError):
    status_code = 404


class RateLimited(MemoraError):
    status_code = 429

    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.retry_after = max(1, retry_after)


class ServiceUnavailable(MemoraError):
    """Every provider that could do the job failed or is out of quota."""

    status_code = 503
