"""Subprocess Execution Guard with timeout enforcement and exception translation."""

import concurrent.futures
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

T = TypeVar("T")


class SubprocessGuardError(Exception):
    """Base exception for SubprocessGuard errors."""


class SubprocessTimeoutError(SubprocessGuardError):
    """Raised when subprocess execution exceeds the timeout limit."""

    def __init__(
        self,
        message: str | None = None,
        cmd: str | list[str] | None = None,
        timeout: float = 0.0,
        stdout: str | bytes | None = None,
        stderr: str | bytes | None = None,
    ) -> None:
        self.cmd = cmd
        self.timeout = timeout
        self.stdout = stdout
        self.stderr = stderr
        formatted_message = message or f"Subprocess execution timed out after {timeout} seconds"
        super().__init__(formatted_message)


class SubprocessExecutionError(SubprocessGuardError):
    """Raised when subprocess execution fails due to OS errors or non-zero return code."""

    def __init__(
        self,
        message: str | None = None,
        cmd: str | list[str] | None = None,
        returncode: int | None = None,
        stdout: str | bytes | None = None,
        stderr: str | bytes | None = None,
    ) -> None:
        self.cmd = cmd
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        formatted_message = (
            message or f"Subprocess execution failed for command '{cmd}' (returncode={returncode})"
        )
        super().__init__(formatted_message)


class SubprocessGuard:
    """Thread-safe timeout-enforced execution guard for subprocess commands and calls."""

    def __init__(self, default_timeout: float = 30.0) -> None:
        if default_timeout <= 0:
            msg = "default_timeout must be positive"
            raise ValueError(msg)
        self.default_timeout = default_timeout

    def run(  # noqa: PLR0913, PLR0917
        self,
        cmd: list[str] | str,
        timeout: float | None = None,
        check: bool = True,  # noqa: FBT001, FBT002
        input: str | bytes | None = None,  # noqa: A002
        capture_output: bool = True,  # noqa: FBT001, FBT002
        text: bool = False,  # noqa: FBT001, FBT002
        env: dict[str, str] | None = None,
        cwd: str | Path | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> subprocess.CompletedProcess[Any]:
        """Execute a subprocess command with strict timeout enforcement."""
        effective_timeout = timeout if timeout is not None else self.default_timeout

        try:
            return subprocess.run(  # noqa: S603
                cmd,
                timeout=effective_timeout,
                check=check,
                input=input,
                capture_output=capture_output,
                text=text,
                env=env,
                cwd=cwd,
                **kwargs,
            )
        except subprocess.TimeoutExpired as err:
            raise SubprocessTimeoutError(
                cmd=cmd,
                timeout=effective_timeout,
                stdout=err.stdout,
                stderr=err.stderr,
            ) from err
        except subprocess.CalledProcessError as err:
            raise SubprocessExecutionError(
                cmd=cmd,
                returncode=err.returncode,
                stdout=err.stdout,
                stderr=err.stderr,
            ) from err
        except (FileNotFoundError, PermissionError, OSError) as err:
            raise SubprocessExecutionError(
                message=str(err),
                cmd=cmd,
                returncode=None,
            ) from err

    def run_func(
        self,
        func: Callable[..., T],
        *args: Any,  # noqa: ANN401
        timeout: float | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> T:
        """Execute a function/callable with timeout enforcement and exception translation."""
        effective_timeout = timeout if timeout is not None else self.default_timeout

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(func, *args, **kwargs)
            try:
                return future.result(timeout=effective_timeout)
            except concurrent.futures.TimeoutError as err:
                cmd_name = getattr(func, "__name__", str(func))
                raise SubprocessTimeoutError(
                    cmd=cmd_name,
                    timeout=effective_timeout,
                ) from err
            except SubprocessGuardError:
                raise
            except subprocess.TimeoutExpired as err:
                cmd_name = getattr(func, "__name__", str(func))
                raise SubprocessTimeoutError(
                    cmd=cmd_name,
                    timeout=effective_timeout,
                    stdout=getattr(err, "stdout", None),
                    stderr=getattr(err, "stderr", None),
                ) from err
            except (
                subprocess.CalledProcessError,
                FileNotFoundError,
                PermissionError,
                OSError,
            ) as err:
                cmd_name = getattr(func, "__name__", str(func))
                returncode = getattr(err, "returncode", None)
                raise SubprocessExecutionError(
                    message=str(err),
                    cmd=cmd_name,
                    returncode=returncode,
                ) from err
