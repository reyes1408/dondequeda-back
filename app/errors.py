class ApiError(Exception):
    def __init__(self, status: int, message: str, code: str | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code

    def as_json(self) -> dict:
        result = {"error": self.message}
        if self.code:
            result["code"] = self.code
        return result
