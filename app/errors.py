class AppError(Exception):
    """A problem the caller can understand and act on. The code never changes meaning."""

    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


HTTP_STATUS = {"RESTAURANT_NOT_FOUND": 404, "UNKNOWN_ALLERGEN": 422}
