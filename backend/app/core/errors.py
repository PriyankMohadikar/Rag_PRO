class FolioError(Exception):
    """A problem worth telling the visitor about. The message is shown as is."""

    status_code = 500


class BadRequest(FolioError):
    status_code = 422


class UploadProblem(BadRequest):
    """Something about the file itself."""


class NotFound(FolioError):
    status_code = 404


class RateLimited(FolioError):
    status_code = 429

    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.retry_after = max(1, retry_after)


class ServiceUnavailable(FolioError):
    """Every provider that could do the job failed or is out of quota."""

    status_code = 503
