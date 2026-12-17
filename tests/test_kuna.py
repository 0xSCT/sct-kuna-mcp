import os
import sys
import unittest
from contextlib import chdir
from pathlib import Path
from subprocess import DEVNULL
from tempfile import TemporaryDirectory
from unittest.mock import patch

import anyio
from mcp.server.mcpserver.exceptions import ToolError

from sct_kuna_mcp.kuna import (
    _collect,
    _document,
    argument,
    binary_path,
    binary_roots,
    run,
)


class BinaryPaths(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("SCT_KUNA_MCP_ROOT", None)
        binary_roots.cache_clear()
        self.addCleanup(binary_roots.cache_clear)
        self.base = Path(self.enterContext(TemporaryDirectory(dir=Path.cwd())))
        self.first = self.base / "work space"
        self.second = self.base / "other"
        self.outside = self.base / "work space-old" / "app"
        for folder in (self.first, self.second, self.outside.parent):
            folder.mkdir()
            (folder / "app").touch()

    def test_unset_uses_startup_directory(self):
        with chdir(self.first):
            self.assertEqual(binary_path("app"), str(self.first / "app"))
        os.environ["SCT_KUNA_MCP_ROOT"] = str(self.base)
        with chdir(self.second):
            self.assertEqual(binary_path("app"), str(self.first / "app"))
            with self.assertRaises(ToolError):
                binary_path(str(self.second / "app"))

    def test_multiple_roots(self):
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(self.base)
        os.environ["SCT_KUNA_MCP_ROOT"] = os.pathsep.join(
            ("~/work space", str(self.second))
        )
        self.assertEqual(binary_path("app"), str(self.first / "app"))
        other = str(self.second / "app")
        self.assertEqual(binary_path(other), other)
        self.assertEqual(binary_path("../other/app"), other)
        (self.first / "subdir").mkdir()
        for path, reason in (
            ("subdir", "not a regular file"),
            ("missing", "Cannot open binary"),
            ("missing/../app", "Cannot open binary"),
            (str(self.outside), "outside"),
            ("../work space-old/app", "outside"),
        ):
            with self.subTest(path=path):
                with self.assertRaises(ToolError) as error:
                    binary_path(path)
                for detail in (self.first, self.second, path, reason):
                    self.assertIn(str(detail), str(error.exception))

    @unittest.skipIf(sys.platform == "win32", "symlinks require privileges")
    def test_symlink_target_must_be_allowed(self):
        os.environ["SCT_KUNA_MCP_ROOT"] = (
            f"{self.first}{os.pathsep}{self.second}"
        )
        link = self.first / "link"
        link.symlink_to(self.outside)
        with self.assertRaises(ToolError) as error:
            binary_path(str(link))
        for detail in (link, self.outside, self.first, "symlink"):
            self.assertIn(str(detail), str(error.exception))
        (self.first / "alias").symlink_to(self.second / "app")
        self.assertEqual(binary_path("alias"), str(self.second / "app"))

    @unittest.skipIf(sys.platform == "win32", "symlinks require privileges")
    def test_dangling_symlink_reports_outside_target(self):
        os.environ["SCT_KUNA_MCP_ROOT"] = str(self.first)
        missing = self.outside.with_name("missing")
        (self.first / "broken").symlink_to(missing)
        with self.assertRaises(ToolError) as error:
            binary_path("broken")
        for detail in ("broken", "outside", "symlink", missing):
            self.assertIn(str(detail), str(error.exception))


class Inputs(unittest.TestCase):
    def test_arguments(self):
        for value in ("", " ", "\0", "a\nb", "--all", " @file", "@-"):
            with self.subTest(value=value), self.assertRaises(ToolError):
                argument(value)

    def test_invalid_documents(self):
        for args, raw in (
            (("functions", "--summary"), b"{}"),
            (("decompile-all",), b'{"functions":"invalid"}'),
            (("read",), b'{"hex":42}'),
            (("disassemble",), b'{"instructions":null}'),
            (("modes",), b'{"modes":[null]}'),
            (("docs",), b"not json"),
        ):
            with self.subTest(args=args), self.assertRaises(ToolError):
                _document(args, bytearray(raw))


class Processes(unittest.IsolatedAsyncioTestCase):
    async def child(self, code):
        return await anyio.open_process(
            [sys.executable, "-c", code], stdin=DEVNULL
        )

    async def test_drains_both_pipes(self):
        proc = await self.child(
            "import sys; sys.stdout.write('x'*200000); "
            "sys.stderr.write('y'*60000)"
        )
        output, diagnostic = await _collect(proc, timeout=3)
        self.assertEqual(output, b"x" * 200000)
        self.assertEqual(diagnostic, "y" * 60000)
        self.assertEqual(proc.returncode, 0)

    async def test_nonzero_preserves_reason(self):
        proc = await self.child("raise SystemExit('bad input')")
        with self.assertRaisesRegex(ToolError, "bad input"):
            await _collect(proc)

    async def test_process_limits(self):
        proc = await self.child("import sys; sys.stderr.write('x'*65537)")
        with self.assertRaisesRegex(ToolError, "output"):
            await _collect(proc)
        self.assertIsNotNone(proc.returncode)
        proc = await self.child("import time; time.sleep(5)")
        with self.assertRaisesRegex(ToolError, "timed out"):
            await _collect(proc, timeout=0.05)
        self.assertNotIn(proc.returncode, (None, 0))

    async def test_cancellation_reaps_child(self):
        proc = await self.child(
            "import time; print('running', flush=True); time.sleep(5)"
        )
        await proc.stdout.receive()
        with anyio.CancelScope() as scope:
            scope.cancel()
            await _collect(proc)
        self.assertTrue(scope.cancelled_caught)
        self.assertNotIn(proc.returncode, (None, 0))

    async def test_failed_calls_release_process_slots(self):
        with anyio.fail_after(3):
            for _ in range(2):
                with self.assertRaises(ToolError):
                    await run("docs", "not-a-topic")
            output, _ = await run("--version")
            self.assertTrue(output.startswith(b"kuna "))
