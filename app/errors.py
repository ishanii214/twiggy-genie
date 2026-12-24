class AppError(Exception):
    """A problem the caller can understand and act on. The code never changes meaning."""

    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


# Shown when the database rejects a value itself, such as an id with a NUL character in it.
INVALID_INPUT = AppError("INVALID_INPUT", "The input contains a value that is not allowed")

HTTP_STATUS = {
    "RESTAURANT_NOT_FOUND": 404,
    "DISH_NOT_FOUND": 404,
    "NOT_IN_CART": 404,
    "ORDER_NOT_FOUND": 404,
    "RESTAURANT_CLOSED": 409,
    "DIFFERENT_RESTAURANT": 409,
    "OUT_OF_DELIVERY_AREA": 409,
    "CART_EMPTY": 409,
    "CONFIRMATION_INVALID": 409,
    "CONFIRMATION_EXPIRED": 409,
    "CONFIRMATION_USED": 409,
    "RECONFIRMATION_INVALID": 409,
    "CART_CHANGED": 409,
    "CANCEL_TOO_LATE": 409,
    "ALREADY_CANCELLED": 409,
    "MAX_TOTAL_EXCEEDED": 422,
    "UNKNOWN_ALLERGEN": 422,
    "INVALID_QUANTITY": 422,
    "INVALID_INPUT": 422,
    "DIET_VIOLATION": 422,
    "ALLERGEN_VIOLATION": 422,
}
