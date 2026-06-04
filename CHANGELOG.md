# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-06-01

### Added
- Initial release.
- `claude-notify install` — detects Claude Code, registers `Stop`,
  `Notification`, and `PostToolUse` hooks, creates `~/.claude-notify`, copies
  sound assets, and writes a default config.
- Three notification categories: completion, approval, error.
- Cross-platform desktop notifications (plyer with native fallbacks for
  macOS/Linux/Windows).
- Cross-platform sound playback with best-effort volume control.
- `test`, `status`, `doctor`, `config show/set/path`, and `uninstall` commands.
- Configurable per-event enable/disable, custom sounds, and volume.
- Rotating file logging at `~/.claude-notify/claude-notify.log`.
