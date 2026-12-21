"""Subprocess Execution Guard with timeout enforcement and exception translation."""

import concurrent.futures
import contextlib
import math
import os
import signal
import subprocess
import sys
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

    @staticmethod
    def _validate_timeout(value: float, name: str) -> float:
        if isinstance(value, bool) or not math.isfinite(value) or value <= 0:
            msg = f"{name} must be positive and finite"
            raise ValueError(msg)
        return float(value)

    def __init__(self, default_timeout: float = 30.0) -> None:
        self.default_timeout = self._validate_timeout(default_timeout, "default_timeout")

    @staticmethod
    def _terminate_process_tree(pid: int) -> None:
        """Terminate an entire process tree across Windows or POSIX."""
        if sys.platform == "win32":
            with contextlib.suppress(Exception):
                subprocess.run(  # nosec B607  # noqa: S603
                    ["taskkill", "/F", "/T", "/PID", str(pid)],  # noqa: S607
                    check=False,
                    capture_output=True,
                    timeout=5.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        else:
            with contextlib.suppress(OSError):
                pgid = os.getpgid(pid)
                if pgid > 1 and pgid != os.getpgrp():
                    os.killpg(pgid, signal.SIGKILL)
                else:
                    os.kill(pid, signal.SIGKILL)

    @staticmethod
    def _prepare_stdio(
        kwargs: dict[str, Any],
        *,
        has_input: bool,
        capture_output: bool,
    ) -> tuple[int | None, int | None, int | None]:
        if has_input:
            if "stdin" in kwargs:
                msg = "stdin and input arguments may not both be used."
                raise ValueError(msg)
            stdin = subprocess.PIPE
        else:
            stdin = kwargs.pop("stdin", None)

        if capture_output:
            if "stdout" in kwargs or "stderr" in kwargs:
                msg = "stdout and stderr arguments may not be used with capture_output."
                raise ValueError(msg)
            stdout = subprocess.PIPE
            stderr = subprocess.PIPE
        else:
            stdout = kwargs.pop("stdout", None)
            stderr = kwargs.pop("stderr", None)

        return stdin, stdout, stderr

    def run(  # noqa: C901, PLR0913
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
        """Execute a subprocess command with timeout enforcement and process-tree cleanup."""
        effective_timeout = (
            self._validate_timeout(timeout, "timeout")
            if timeout is not None
            else self.default_timeout
        )

        stdin, stdout, stderr = self._prepare_stdio(
            kwargs,
            has_input=input is not None,
            capture_output=capture_output,
        )

        if sys.platform == "win32":
            if "creationflags" not in kwargs:
                kwargs["creationflags"] = getattr(
                    subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
                )
        elif "start_new_session" not in kwargs:
            kwargs["start_new_session"] = True

        if kwargs.get("shell"):
            msg = "shell=True is forbidden in SubprocessGuard"
            raise ValueError(msg)

        if (text or kwargs.get("universal_newlines")) and "encoding" not in kwargs:
            kwargs["encoding"] = "utf-8"
            kwargs.setdefault("errors", "replace")

        try:
            proc: subprocess.Popen[Any] = subprocess.Popen(  # noqa: S603
                cmd,
                stdin=stdin,
                stdout=stdout,
                stderr=stderr,
                text=text,
                env=env,
                cwd=cwd,
                **kwargs,
            )
        except (FileNotFoundError, PermissionError, OSError, ValueError) as err:
            raise SubprocessExecutionError(
                message=str(err),
                cmd=cmd,
                returncode=None,
            ) from err

        try:
            out, err = proc.communicate(input=input, timeout=effective_timeout)
        except subprocess.TimeoutExpired as exc:
            self._terminate_process_tree(proc.pid)
            try:
                drain_out, drain_err = proc.communicate(timeout=1.0)
            except Exception:  # noqa: BLE001
                with contextlib.suppress(Exception):
                    proc.kill()
                drain_out, drain_err = None, None

            out_val = drain_out if drain_out is not None else exc.stdout
            err_val = drain_err if drain_err is not None else exc.stderr

            raise SubprocessTimeoutError(
                cmd=cmd,
                timeout=effective_timeout,
                stdout=out_val,
                stderr=err_val,
            ) from exc
        except BaseException:
            self._terminate_process_tree(proc.pid)
            with contextlib.suppress(Exception):
                proc.wait(timeout=1.0)
            raise

        if check and proc.returncode != 0:
            raise SubprocessExecutionError(
                cmd=cmd,
                returncode=proc.returncode,
                stdout=out,
                stderr=err,
            )

        return subprocess.CompletedProcess(
            args=cmd,
            returncode=proc.returncode if proc.returncode is not None else 0,
            stdout=out,
            stderr=err,
        )

    def run_func(
        self,
        func: Callable[..., T],
        *args: Any,  # noqa: ANN401
        timeout: float | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> T:
        """Execute a function/callable with timeout enforcement and exception translation."""
        effective_timeout = (
            self._validate_timeout(timeout, "timeout")
            if timeout is not None
            else self.default_timeout
        )

        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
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
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
