# SCT Kuna Decompiler MCP Server

![Version](https://img.shields.io/badge/version-0.2.0-blue)
![Python](https://img.shields.io/badge/python-3.14%2B-3776AB)
![License](https://img.shields.io/badge/license-SCT--PL-green)
![MCP](https://img.shields.io/badge/MCP-stdio-555555)

Kuna Decompiler MCP Server

## Install

Put [Kuna](https://github.com/Noelo-Lab/kuna) on `PATH`. From the checkout:

```bash
export PYENV_ROOT="$HOME/.pyenv"
[[ -d $PYENV_ROOT/bin ]] && export PATH="$PYENV_ROOT/bin:$PATH"
eval "$(pyenv init -)"
pyenv shell 3.14.3
python -m pip install .
```

To install the wheel instead, replace the last command with:

```bash
python -m pip install dist/sct_kuna_mcp-0.2.0-py3-none-any.whl
```

Put `sct-kuna-mcp` and `kuna` on `PATH`. Both clients below use stdio.

### Binary directories

Set the allowed directories in the server environment before launch:

```sh
export SCT_KUNA_MCP_ROOT=/path/to/workspaces
```

Separate absolute paths with `:` on macOS/Linux or `;` on Windows. `~` expands
at startup. Empty entries, missing directories and filesystem roots prevent
startup. Restart the server after changes.

With this setting, wrappers can `exec sct-kuna-mcp` without `cd`. If unset,
the server uses its startup directory. Start it in the workspace, not the
package directory.

### OpenCode v2

`opencode.jsonc`:

```json
{
  "mcp": {
    "servers": {
      "kuna": { "type": "local", "command": ["sct-kuna-mcp"] }
    }
  }
}
```

### Oh-My-~~Pi~~

`.omp/mcp.json`:

```json
{
  "mcpServers": {
    "kuna": { "type": "stdio", "command": "sct-kuna-mcp" }
  }
}
```

## How tu use

Ask your agent: `Summarize ./app, then decompile main and list its callers.`

Relative paths start at the first allowed directory. Absolute paths may use
any allowed directory. Symlinks must resolve to regular files within those
directories. Pass names or Kuna's `address_hex` strings as targets.
The server never executes the input or exports files.

| Tool | Use |
| --- | --- |
| `summary` | Find entry points and large functions. |
| `list_functions` | Filter names by regex and sort by address, size or name. |
| `find_strings` | Find text and the functions that use it. |
| `xrefs` | Follow references `to` or `from` a target. |
| `decompile` | Read pseudocode for one target or a list of up to eight. |
| `disassemble` | Check up to 256 instructions. |
| `read_bytes` | Read up to 4096 mapped bytes as hex. |
| `crypto` | Locate algorithm indicators and their referring functions. |
| `version` | Show the installed Kuna version. |
| `list_modes` | Compare decompilation presets. |
| `docs` | List topics or search one with `topic` and `search`. |

Pass `next_offset` as `offset` until null. Pages default to 25 rows, max 100.
Replies are capped at 64 KiB. Each Kuna process times out after 120 seconds.

## Test

After installation, with `cc`, Kuna and Ruff on `PATH`:

```bash
python -W error -m unittest discover -s tests -v
ruff check src tests
ruff format --check src tests
```

## Author

Blue DeviL // SCT

## LICENSE

SCT-PL
