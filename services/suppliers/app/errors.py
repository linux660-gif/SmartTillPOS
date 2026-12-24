class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


class ConflictError(ServiceError):
    def __init__(self, message: str):
        super().__init__(409, "CONFLICT", message)
