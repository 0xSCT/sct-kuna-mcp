# Changelog

This log follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-17

### Added

- PyPI classifiers, search keywords and links to the repository, issue tracker
  and changelog.
- Build instructions for the wheel and source distribution.
- An optional pyenv wrapper example for MCP clients.

### Fixed

- Corrected the optional Oh My Pi JSON example and the usage heading.

## [0.2.0] - 2026-12-16

### Added

- `SCT_KUNA_MCP_ROOT` sets one or more allowed binary directories at startup.
  Relative paths start in the first directory.

### Changed

- The server lists allowed directories. Path errors now show the rejected
  path and explain why access failed.

### Security

- Startup rejects filesystem roots and invalid directory lists. Only an unset
  variable defaults to the launch directory.

## [0.1.0] - 2026-12-16

### Added

- Eleven read-only Kuna tools for local MCP clients over stdio.
