"""Resilient execution engine providing retries with exponential backoff via tenacity."""

from collections.abc import Callable
from typing import TypeVar

from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

T = TypeVar("T")


class ResilientExecutionEngine:
    """Wraps transient I/O and network calls with exponential backoff retries."""

    def __init__(
        self,
        max_attempts: int = 3,
        min_delay: float = 0.1,
        max_delay: float = 1.0,
        retry_exceptions: tuple[type[BaseException], ...] = (OSError, TimeoutError),
    ) -> None:
        if max_attempts < 1:
            msg = f"max_attempts must be >= 1, got {max_attempts}"
            raise ValueError(msg)
        self.max_attempts = max_attempts
        self.min_delay = max(0.0, min_delay)
        self.max_delay = max(self.min_delay, max_delay)
        self.retry_exceptions = retry_exceptions

    def execute(self, func: Callable[[], T]) -> T:
        """Execute a callable with retry policy for configured transient exceptions.

        Args:
            func: Zero-argument callable to execute.

        Returns:
            The return value of func upon successful completion.

        Raises:
            BaseException: Re-raises the underlying exception when max retry attempts are exhausted
                           or if a non-retryable exception is encountered.
        """
        retryer = Retrying(
            stop=stop_after_attempt(self.max_attempts),
            wait=wait_exponential(min=self.min_delay, max=self.max_delay),
            retry=retry_if_exception_type(self.retry_exceptions),
            reraise=True,
        )
        return retryer(func)
