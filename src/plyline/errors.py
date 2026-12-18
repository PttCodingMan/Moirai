class Stop(Exception):
    """Ends the command with this exit code and message"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message
