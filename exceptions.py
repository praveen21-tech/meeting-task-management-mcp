class TaskNotFoundError(Exception):
    """Raised when a task_id or meeting_id does not exist in the store."""
    pass


class InvalidStatusError(Exception):
    """Raised when an invalid status value is provided for a task update."""
    pass


class GroqAPIError(Exception):
    """Raised when the Groq API returns an error or times out."""
    pass


class TranscriptionError(Exception):
    """Raised when audio transcription fails or the format is unsupported."""
    pass
