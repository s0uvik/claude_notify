# claude-notify

Desktop notifications and sounds for [Claude Code](https://claude.com/claude-code).
Get a toast and a distinct chime when Claude **finishes a task**, **needs your
input**, or **a tool fails** — so you can step away and come back when it
matters.

- 🔔 Native desktop notifications on **Windows, macOS, and Linux**
- 🔊 Distinct sound per event (completion / approval / error)
- 🎚️ Configurable volume, per-event toggles, custom sounds
- 🪝 One-command install that wires itself into Claude Code's hooks
- 🪵 Rotating logs and a `doctor` command for painless debugging

---

## Quick Start

1. **Install the tool:**
   ```bash
   uv tool install claude-notify
   ```

2. **Register with Claude Code:**
   ```bash
   claude-notify install
   ```
   *This detects your Claude Code configuration and wires in the hooks automatically.*

3. **Verify it works:**
   ```bash
   claude-notify test
   ```

---

## Usage

`claude-notify` runs automatically in the background whenever you use [Claude Code](https://claude.com/claude-code). You do **not** need to keep a separate window open.

### Daily Flow
- **Step Away:** Feel free to switch tabs or walk away during long tasks.
- **Get Notified:** You'll hear a chime and see a toast when:
    - ✅ Claude finishes a turn (`completion`)
    - ✋ Claude needs your input or approval (`approval`)
    - ❌ A tool execution fails (`error`)
- **Stay Productive:** Click the notification or just follow the sound to jump back in exactly when needed.

### Common Commands
| Command | Action |
| :--- | :--- |
| `claude-notify status` | Check if hooks are active and see current settings |
| `claude-notify doctor` | Diagnose sound or notification issues |
| `claude-notify config set volume 0.5` | Adjust the chime volume (0.0 to 1.0) |
| `claude-notify config set enabled false` | Temporarily mute all notifications |

---

## How it works

Claude Code fires hooks at key moments and runs them as subprocesses, passing a
JSON payload on stdin. `claude-notify` maps three of them to notifications:

| Claude Code hook | Category     | When it fires                          |
| ---------------- | ------------ | -------------------------------------- |
| `Stop`           | `completion` | Claude finished its turn               |
| `Notification`   | `approval`   | Claude needs input or permission       |
| `PostToolUse`    | `error`      | A tool reported a failure *(only then)* |

The `PostToolUse` handler inspects `tool_response` and fires **only** on actual
failures (error markers, non-zero exit codes), so you are not pinged after every
successful tool call.

Each hook handler is fully guarded: it logs, notifies, and always exits 0 — it
can never crash or stall a Claude Code session.

---

## Commands

```text
claude-notify install [--force-sounds]   Wire into Claude Code
claude-notify uninstall [--purge]         Remove hooks (and optionally data)
claude-notify test [category]             Fire a sample notification + sound
claude-notify status                      Show config + install state
claude-notify doctor                      Diagnose the environment
claude-notify config show                 Print the config file
claude-notify config path                 Print the config file path
claude-notify config set <key> <value>    Change a setting
claude-notify --version
```

### Configuration

Config lives at `~/.claude-notify/config.toml` (see [`examples/config.toml`](examples/config.toml)).

```bash
# Mute everything temporarily
claude-notify config set enabled false

# Sound off, keep toasts
claude-notify config set sound_enabled false

# Quieter
claude-notify config set volume 0.3

# Disable just the error pings
claude-notify config set error.enabled false

# Use your own sound for completion (drop the file in ~/.claude-notify/sounds/)
claude-notify config set completion.sound my-chime.wav

# More verbose logs
claude-notify config set log_level DEBUG
```

| Key                     | Type        | Default | Meaning                              |
| ----------------------- | ----------- | ------- | ------------------------------------ |
| `enabled`               | bool        | `true`  | Master switch                        |
| `notifications_enabled` | bool        | `true`  | Toggle desktop toasts                |
| `sound_enabled`         | bool        | `true`  | Toggle sounds                        |
| `volume`                | float 0–1   | `0.7`   | Playback volume (best-effort)        |
| `log_level`             | string      | `INFO`  | `DEBUG`/`INFO`/`WARNING`/`ERROR`     |
| `<category>.enabled`    | bool        | `true`  | Per-category toggle                  |
| `<category>.sound`      | string      | `""`    | Custom WAV filename (in sounds dir)  |

Categories: `completion`, `approval`, `error`.

---

## Manual hook setup (optional)

`install` does this for you, but if you prefer to edit Claude Code's
`settings.json` by hand, copy [`examples/claude-settings.json`](examples/claude-settings.json)
into `~/.claude/settings.json`.

---

## Platform notes

| OS      | Notifications              | Sound                          | Volume |
| ------- | -------------------------- | ------------------------------ | ------ |
| Windows | WinRT toast via PowerShell | `winsound` (stdlib)            | system |
| macOS   | `osascript`                | `afplay`                       | ✅      |
| Linux   | `notify-send`              | `paplay` / `ffplay` / `aplay`  | ✅ (paplay/ffplay) |

`plyer`, if installed, is preferred for notifications on all platforms with the
above as fallbacks. On Linux, install `libnotify` (`notify-send`) and a player
such as `pulseaudio-utils` (`paplay`).

---

## Troubleshooting

```bash
claude-notify doctor          # checks assets, hooks, backends, players
```

Logs: `~/.claude-notify/claude-notify.log` (rotating, set `log_level = DEBUG`).

- **No notification on Linux** — install `libnotify-bin`.
- **No sound on Linux** — install `pulseaudio-utils` or `ffmpeg`.
- **Hooks not firing** — restart Claude Code; confirm with `claude-notify status`.

---

## Development

```bash
git clone https://github.com/souvik/claude-notify
cd claude-notify
uv sync --extra dev --extra desktop

uv run pytest             # tests
uv run ruff check .       # lint
uv run mypy src           # types
python scripts/gen_sounds.py   # regenerate sound assets
```

Run the CLI from source without installing:

```bash
uv run python -m claude_notify --help
```

### Project layout

```
claude-notify/
├── pyproject.toml
├── README.md / LICENSE / CHANGELOG.md
├── examples/
│   ├── claude-settings.json     # manual hook config
│   └── config.toml              # annotated example config
├── scripts/
│   └── gen_sounds.py            # regenerate WAV assets
├── src/claude_notify/
│   ├── cli.py                   # Typer CLI (entry point)
│   ├── __main__.py              # `python -m claude_notify`
│   ├── paths.py                 # all filesystem paths
│   ├── config.py                # config model + TOML I/O
│   ├── logging_setup.py         # rotating file logger
│   ├── notifier.py              # desktop notification manager
│   ├── sounds.py                # sound manager
│   ├── hooks.py                 # hook event handlers
│   ├── installer.py             # install/uninstall logic
│   └── assets/sounds/*.wav      # bundled cues
└── tests/
```

---

## Release

Publishing to PyPI (maintainers):

```bash
# 1. Bump the version in pyproject.toml and src/claude_notify/__init__.py,
#    update CHANGELOG.md.

# 2. Build with uv.
uv build                 # -> dist/*.whl and dist/*.tar.gz

# 3. Sanity-check the wheel includes the sound assets.
python -m zipfile -l dist/claude_notify-*.whl | grep assets/sounds

# 4. Publish.
uv publish               # uses UV_PUBLISH_TOKEN or prompts

# 5. Tag the release.
git tag v0.1.0 && git push --tags
```

Verify a clean end-to-end install:

```bash
uv tool install claude-notify
claude-notify install
claude-notify test
```

---

## License

MIT © 2026 Souvik. See [LICENSE](LICENSE).
