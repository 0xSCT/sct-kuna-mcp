# SCT Kuna Decompiler MCP Server

![Version](https://img.shields.io/badge/version-0.2.1-blue)
![Python](https://img.shields.io/badge/python-3.14%2B-3776AB)
![License](https://img.shields.io/badge/license-SCT--PL-green)
![MCP](https://img.shields.io/badge/MCP-stdio-050505)

Kuna Decompiler MCP Server

## Install

Install [Kuna][01] and be sure it is on `PATH`.

I personally use pyenv, this is an optional part for you:

```bash
export PYENV_ROOT="$HOME/.pyenv"
[[ -d $PYENV_ROOT/bin ]] && export PATH="$PYENV_ROOT/bin:$PATH"
eval "$(pyenv init -)"
pyenv shell 3.14.3
python -m pip install .
```

To install the wheel instead, replace the last command with:

```bash
python -m pip install dist/sct_kuna_mcp-0.2.1-py3-none-any.whl
```

Be sure `sct-kuna-mcp` and `kuna` on `PATH`. Both clients below use stdio.

### Wrapper for agent configs

Because I use different `pyenv` versions I have created a wrapper for
my mcp server. This is totally personal preference.

```sh
#!/usr/bin/env sh

set -e

# pyenv setup
export PYENV_ROOT="$HOME/.pyenv"
export PATH="$PYENV_ROOT/bin:$PATH"

eval "$(pyenv init -)"

# Select Python version
pyenv shell 3.14.11

exec sct-kuna-mcp
```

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

### Oh-My-Pi

`.omp/mcp.json`:

```json
{
  "mcpServers": {
    "kuna": { "type": "stdio", "command": "sct-kuna-mcp" }
  }
}
```

Optional:

```json
{
  "mcpServers": {
    "sct-kuna-mcp": {
      "command": "sh",
      "args": ["-c", "/opt/scttools/mcp/sct-kuna-mcp/sct-run.sh"]
    }
  }
}
```

## How to use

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

## How to build

Run from the repository root (I am using python 3.14+):

```bash
python -m pip install build
python -m build
```

This creates a wheel (`.whl`) and a source archive (`.tar.gz`) in `dist/`.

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

[01]: https://github.com/Noelo-Lab/kuna
