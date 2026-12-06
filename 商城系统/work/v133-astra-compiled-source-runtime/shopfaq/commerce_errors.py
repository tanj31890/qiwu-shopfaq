"""Expected domain and request errors for the private demo commerce API."""

from support import SupportError


class CommerceError(SupportError):
    def __init__(self, status, code, message):
        super().__init__(status, message)
        self.code = code
