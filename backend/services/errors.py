"""One error type for every refused action (prd.md section 4.3)."""


class AppError(Exception):
    def __init__(self, code: str, message: str, suggestion: str = "", status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.suggestion = suggestion
        self.status = status

    def body(self) -> dict:
        return {"code": self.code, "message": self.message, "suggestion": self.suggestion}
