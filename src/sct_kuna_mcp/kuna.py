"""Local file selection and bounded Kuna subprocesses."""

import json
import os
from contextlib import suppress
from functools import cache
from pathlib import Path
from subprocess import DEVNULL
from typing import Any

import anyio
from anyio.abc import ByteReceiveStream, Process
from mcp.server.mcpserver.exceptions import ToolError

_slots = anyio.Semaphore(2)
_payloads = {
    "summary": ("summary", dict),
    "functions": ("functions", list),
    "decompile": ("functions", list),
    "decompile-all": ("functions", list),
    "disassemble": ("instructions", list),
    "read": ("hex", str),
    "xrefs": ("xrefs", list),
    "strings": ("strings", list),
    "crypto": ("constants", list),
    "modes": ("modes", list),
    "docs": ("topics", list),
}


def argument(value: str) -> str:
    if not value.strip() or not value.isprintable():
        raise ToolError("Expected a nonempty, printable argument")
    if value.lstrip().startswith(("-", "@")):
        raise ToolError("Flags and file selectors are not allowed")
    return value


@cache
def binary_roots() -> tuple[Path, ...]:
    setting = os.getenv("SCT_KUNA_MCP_ROOT")
    entries = [Path.cwd()] if setting is None else setting.split(os.pathsep)
    roots = []
    for entry in entries:
        root = Path(entry).expanduser()
        if not root.is_absolute():
            raise ValueError(f"Expected an absolute directory, got {entry!r}")
        root = root.resolve(strict=True)
        if root == root.parent:
            raise ValueError(f"Refusing filesystem root {root}")
        if not root.is_dir():
            raise ValueError(f"Not a directory: {root}")
        roots.append(root)
    return tuple(roots)


def binary_path(binary: str) -> str:
    roots = binary_roots()
    path = roots[0] / argument(binary)
    failure = None
    try:
        path = path.resolve(strict=True)
    except OSError as exc:
        failure = exc
        path = path.resolve()  # Diagnose broken links, never authorize them.

    if not any(path.is_relative_to(root) for root in roots):
        reason = "Binary or symlink target is outside allowed roots"
    elif failure is not None:
        reason = f"Cannot open binary: {failure.strerror}"
    elif not path.is_file():
        reason = "Binary is not a regular file"
    else:
        return str(path)

    allowed = ", ".join(map(str, roots))
    checked = f", checked {path}" if str(path) != binary else ""
    raise ToolError(
        f"{reason}. Allowed roots: {allowed} (got {binary}{checked})"
    )


async def _collect(
    proc: Process, timeout: float = 120
) -> tuple[bytearray, str]:
    stdout, stderr = bytearray(), bytearray()

    async def drain(
        stream: ByteReceiveStream, buffer: bytearray, limit: int
    ) -> None:
        async for chunk in stream:
            if len(buffer) + len(chunk) > limit:
                readers.cancel_scope.cancel()
                return
            buffer.extend(chunk)

    try:
        with anyio.fail_after(timeout):
            assert proc.stdout is not None and proc.stderr is not None
            async with anyio.create_task_group() as readers:
                readers.start_soon(drain, proc.stdout, stdout, 16 * 1024 * 1024)
                readers.start_soon(drain, proc.stderr, stderr, 64 * 1024)
            if readers.cancel_scope.cancel_called:
                raise ToolError("Kuna output too large; narrow the selection")
            status = await proc.wait()
    except TimeoutError as exc:
        raise ToolError(f"Kuna timed out after {timeout}s") from exc
    finally:
        with anyio.CancelScope(shield=True):
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
            await proc.aclose()

    diagnostic = stderr.decode(errors="replace").strip()
    if status:
        raise ToolError(f"Kuna exited {status}: {diagnostic[:2048]}")
    if not stdout:
        raise ToolError(diagnostic[:2048] or "Kuna returned no output")
    return stdout, diagnostic


async def run(*args: str) -> tuple[bytearray, str]:
    async with _slots:
        try:
            proc = await anyio.open_process(["kuna", *args], stdin=DEVNULL)
        except FileNotFoundError as exc:
            raise ToolError("Cannot find kuna on PATH") from exc
        except OSError as exc:
            raise ToolError(f"Cannot start Kuna: {exc.strerror}") from exc
        return await _collect(proc)


def _document(args: tuple[str, ...], output: bytearray) -> dict[str, Any]:
    try:
        result = json.loads(output)
    except ValueError as exc:
        raise ToolError("Kuna did not return valid JSON") from exc
    if args[0] == "docs" and isinstance(result, list):
        result = {"topics": result}
    if not isinstance(result, dict):
        raise ToolError("Expected a JSON object from Kuna")
    if error := result.get("error"):
        raise ToolError(str(error)[:2048])

    command = "summary" if "--summary" in args else args[0]
    key, expected = _payloads[command]
    value = result.get(key)
    if not isinstance(value, expected) or (
        isinstance(value, list) and any(not isinstance(v, dict) for v in value)
    ):
        raise ToolError(f"Invalid or missing {key} in Kuna response")
    return result


async def data(*args: str) -> dict[str, Any]:
    output, diagnostic = await run(*args, "--json")
    result = _document(args, output)
    if diagnostic:
        result["diagnostic"] = diagnostic
    return result
