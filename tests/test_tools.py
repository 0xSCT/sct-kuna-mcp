import os
import shutil
import subprocess
import unittest
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mcp import Client, StdioServerParameters
from mcp.server.mcpserver.exceptions import ToolError

from sct_kuna_mcp.kuna import binary_roots

with patch.dict(os.environ):
    os.environ.pop("SCT_KUNA_MCP_ROOT", None)
    from sct_kuna_mcp.server import _page, _reply, mcp


class Tools(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.dict(os.environ))
        os.environ.pop("SCT_KUNA_MCP_ROOT", None)
        binary_roots.cache_clear()
        cls.addClassCleanup(binary_roots.cache_clear)
        directory = cls.enterClassContext(TemporaryDirectory(dir=Path.cwd()))
        cls.binary = str(Path(directory) / "tiny program")
        source = Path(__file__).with_name("sample.c")
        subprocess.run(["cc", "-O0", source, "-o", cls.binary], check=True)

    async def query(self, client, name, **args):
        result = await client.call_tool(name, args)
        self.assertFalse(result.is_error, result.content)
        return result.structured_content

    async def test_discovery(self):
        async with Client(mcp) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual(
                client.server_info.version, version("sct-kuna-mcp")
            )
        self.assertEqual(
            {tool.name for tool in tools},
            {
                "summary",
                "list_functions",
                "find_strings",
                "xrefs",
                "decompile",
                "disassemble",
                "read_bytes",
                "crypto",
                "version",
                "list_modes",
                "docs",
            },
        )
        self.assertTrue(all(t.annotations.read_only_hint for t in tools))

    async def test_launcher_outside_binary_roots(self):
        first = Path(self.binary).parent
        base = Path(self.enterContext(TemporaryDirectory(dir=Path.cwd())))
        launcher = base / "install"
        second = base / "samples"
        launcher.mkdir()
        second.mkdir()
        external = second / "app"
        shutil.copyfile(self.binary, external)
        local = launcher / "app"
        shutil.copyfile(self.binary, local)
        params = StdioServerParameters(command="sct-kuna-mcp", cwd=launcher)
        async with Client(params) as client:
            await self.query(client, "summary", binary=str(local))
            denied = await client.call_tool("summary", {"binary": self.binary})
            self.assertTrue(denied.is_error)
            self.assertIn(str(launcher), denied.content[0].text)

        params = StdioServerParameters(
            command="sct-kuna-mcp",
            cwd=launcher,
            env={"SCT_KUNA_MCP_ROOT": f"{first}{os.pathsep}{second}"},
        )
        async with Client(params) as client:
            for root in (first, second):
                self.assertIn(str(root), client.instructions)
            summary = await self.query(
                client, "summary", binary=Path(self.binary).name
            )
            self.assertTrue(summary["summary"]["entry"]["address_hex"])
            functions = await self.query(
                client,
                "list_functions",
                binary=str(external),
                pattern="^_?main$",
            )
            name = functions["functions"][0]["name"]
            code = await self.query(
                client, "decompile", binary=self.binary, target=name
            )
            self.assertIn("main", code["functions"][0]["code"])
            denied = await client.call_tool("summary", {"binary": str(local)})
            self.assertTrue(denied.is_error)
            for path in (first, second, local):
                self.assertIn(str(path), denied.content[0].text)

    async def test_metadata(self):
        async with Client(mcp) as client:
            version = await self.query(client, "version")
            self.assertRegex(version["version"], r"^\d+\.\d+")
            modes = await self.query(client, "list_modes")
            names = {m["name"] for m in modes["modes"] if m["summary"]}
            presets = {"auto", "fast", "reliable", "aggressive"}
            self.assertLessEqual(presets, names)
            index = await self.query(client, "docs")
            self.assertIn("cli", {item["topic"] for item in index["topics"]})
            args = {"topic": "cli", "search": "DECOMPILE", "limit": 1}
            first = await self.query(client, "docs", **args)
            second = await self.query(
                client, "docs", **args, offset=first["next_offset"]
            )
            one, two = first["lines"][0], second["lines"][0]
            self.assertIn("decompile", one["text"].lower())
            self.assertGreater(two["line"], one["line"])
            error = await client.call_tool("docs", {"topic": "not-a-topic"})
            self.assertTrue(error.is_error)

    async def test_doc_search_is_literal_and_nonempty(self):
        async with Client(mcp) as client:
            result = await self.query(
                client, "docs", topic="cli", search="--mode", limit=1
            )
            self.assertIn("--mode", result["lines"][0]["text"].lower())
            for invalid in ("", "  ", "two\nlines"):
                with self.subTest(search=invalid):
                    error = await client.call_tool(
                        "docs", {"topic": "cli", "search": invalid}
                    )
                    self.assertTrue(error.is_error)

    async def test_inventory(self):
        async with Client(mcp) as client:
            summary = await self.query(client, "summary", binary=self.binary)
            self.assertTrue(summary["summary"]["entry"]["address_hex"])
            args = {
                "binary": self.binary,
                "pattern": "^_?(main|show_marker)$",
                "sort": "name",
                "limit": 1,
            }
            first = await self.query(client, "list_functions", **args)
            self.assertEqual(first["next_offset"], 1)
            last = await self.query(client, "list_functions", **args, offset=1)
            self.assertTrue(first["functions"][0]["name"].endswith("main"))
            name = last["functions"][0]["name"]
            self.assertTrue(name.endswith("show_marker"))
            self.assertIsNone(last["next_offset"])
            args["pattern"] = "^no_such_symbol$"
            empty = await self.query(client, "list_functions", **args)
            self.assertEqual(empty["functions"], [])
            self.assertIsNone(empty["next_offset"])

    async def test_indicator_and_string_owners(self):
        async with Client(mcp) as client:
            strings = await self.query(
                client, "find_strings", binary=self.binary, pattern="expand"
            )
            marker = strings["strings"][0]
            self.assertEqual(marker["text"], "expand 32-byte k")
            hits = await self.query(
                client, "crypto", binary=self.binary, algorithm="ChaCha"
            )
            constant = next(
                row
                for row in hits["constants"]
                if row["address_hex"] == marker["address_hex"]
            )
            self.assertIn("chacha", constant["algorithm"].lower())
            for row in (marker, constant):
                self.assertGreater(row["xrefs_count"], 0)
                owner = row["functions"][0]["name"]
                self.assertTrue(owner.endswith("show_marker"))

    async def test_inspection(self):
        async with Client(mcp) as client:
            args = {"binary": self.binary, "target": "show_marker"}
            refs = await self.query(client, "xrefs", **args, kind="call")
            caller = refs["xrefs"][0]["from_function"]
            self.assertTrue(caller["name"].endswith("main"))
            outgoing = await self.query(
                client,
                "xrefs",
                binary=self.binary,
                target=caller["address_hex"],
                direction="from",
                kind="call",
            )
            address = refs["target"]["address_hex"]
            targets = {row["to_address_hex"] for row in outgoing["xrefs"]}
            self.assertIn(address, targets)
            for target in ("show_marker", address):
                args["target"] = target
                output = await self.query(client, "decompile", **args)
                body = output["functions"][0]
                self.assertEqual(body["address_hex"], address)
                self.assertIn("show_marker", body["code"])
            asm = await self.query(client, "disassemble", **args, count=1)
            self.assertEqual(len(asm["instructions"]), 1)
            insn = asm["instructions"][0]
            raw = await self.query(
                client, "read_bytes", **args, size=insn["size"]
            )
            self.assertEqual(raw["hex"], insn["bytes"])

    async def test_batch(self):
        async with Client(mcp) as client:
            missing = [f"missing_{i}_" + "x" * 900 for i in range(3)]
            batch = await self.query(
                client,
                "decompile",
                binary=self.binary,
                target=["main", *missing, "unknown_symbol", "show_marker"],
            )
            names = {
                f["name"].lstrip("_") for f in batch["functions"] if f["code"]
            }
            self.assertEqual(names, {"main", "show_marker"})
            for name in [*missing, "unknown_symbol"]:
                self.assertIn(name, batch["diagnostic"])
            for bad in ([], ["main"] * 9, ["a,b", "c"], "--help", ["@f"]):
                with self.subTest(target=bad):
                    result = await client.call_tool(
                        "decompile", {"binary": self.binary, "target": bad}
                    )
                    self.assertTrue(result.is_error)

    async def test_limits(self):
        cases = [
            ("list_functions", {"limit": 101}),
            ("crypto", {"offset": -1}),
            ("xrefs", {"target": "main", "direction": "bad"}),
            ("read_bytes", {"target": "main", "size": 4097}),
            ("disassemble", {"target": "main", "count": 257}),
        ]
        async with Client(mcp) as client:
            for name, options in cases:
                with self.subTest(name=name):
                    reply = await client.call_tool(
                        name, {"binary": self.binary, **options}
                    )
                    self.assertTrue(reply.is_error)

    def test_reference_boundary(self):
        data = {"xrefs": ["a", "b"], "data_refs": ["c", "d"]}
        page = _page(data, 1, 2, "xrefs", "data_refs")
        self.assertEqual(page["xrefs"], ["b"])
        self.assertEqual(page["data_refs"], ["c"])
        self.assertEqual(page["next_offset"], 3)

    def test_unicode_reply_limit(self):
        with self.assertRaises(ToolError):
            _reply({"lines": ["界" * 22000]})
