import os
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import Client, StdioServerParameters


class InstalledServer(unittest.IsolatedAsyncioTestCase):
    def startup_error(self, cwd, setting=None):
        env = os.environ.copy()
        if setting is None:
            env.pop("SCT_KUNA_MCP_ROOT", None)
        else:
            env["SCT_KUNA_MCP_ROOT"] = setting
        server = subprocess.run(
            [shutil.which("sct-kuna-mcp")],
            check=False,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertNotEqual(server.returncode, 0)
        self.assertEqual(server.stdout, "")
        self.assertIn("SCT_KUNA_MCP_ROOT", server.stderr)
        self.assertNotIn("Traceback", server.stderr)
        return server.stderr

    def test_refuses_filesystem_root(self):
        error = self.startup_error(Path.cwd().anchor)
        self.assertIn("filesystem root", error)
        self.assertIn("Set SCT_KUNA_MCP_ROOT", error)

    def test_invalid_setting_never_falls_back(self):
        base = Path(self.enterContext(TemporaryDirectory(dir=Path.cwd())))
        for setting in (
            "",
            "relative",
            str(base) + os.pathsep,
            f"{base}{os.pathsep}{base / 'missing'}",
            str(Path(__file__).resolve()),
            base.anchor,
        ):
            with self.subTest(setting=setting):
                self.startup_error(base, setting)

    async def test_stdio(self):
        modes = {"auto": "2026-07-28", "legacy": "2025-11-25"}
        for mode, revision in modes.items():
            with self.subTest(mode=mode):
                params = StdioServerParameters(
                    command="sct-kuna-mcp", env={"PYTHONWARNINGS": "error"}
                )
                async with Client(params, mode=mode) as client:
                    self.assertEqual(client.protocol_version, revision)
                    tools = await client.list_tools()
                    self.assertIn("decompile", {t.name for t in tools.tools})
                    reply = await client.call_tool("version", {})
                    self.assertFalse(reply.is_error, reply.content)
                    version = reply.structured_content["version"]
                    self.assertIn(version, reply.content[0].text)

    async def test_missing_kuna(self):
        empty = self.enterContext(TemporaryDirectory(dir=Path.cwd()))
        params = StdioServerParameters(
            command=shutil.which("sct-kuna-mcp"),
            env={"PATH": empty, "PYTHONWARNINGS": "error"},
        )
        async with Client(params) as client:
            reply = await client.call_tool("version", {})
            self.assertTrue(reply.is_error)
            self.assertIn("PATH", reply.content[0].text)
