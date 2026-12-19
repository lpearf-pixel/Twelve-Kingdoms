# Local worker

The worker is deliberately kept separate from the public character data. Its
SQLite database, logs, review decisions, settings and audit reports default to
`~/services/twelve-kingdoms-worker/`; only the source and this guide live here.

Run from this checkout with `sh bin/tk-worker <command>`, or install a private
copy with `tk-worker install`. Use `--home DIR` and `--project DIR` before the
command to override the paths.

```text
tk-worker doctor
tk-worker install
tk-worker run-once
tk-worker status
tk-worker start | stop | restart
tk-worker logs [--tail N]
tk-worker queue
tk-worker report
tk-worker gaps
tk-worker review [--port 8765]
tk-worker review add --character-id C001 --image-id REF-1 \
  --source-url https://example.org/source --image-url https://example.org/image.jpg \
  --variant-id school --concern "identity" --evidence "..." --recommendation "..."
tk-worker retry TASK_ID
tk-worker uninstall
```

The initial executor is deterministic L0 only. Cloud Codex and local Ollama are
disabled in `config/settings.json`; no API key, token, or source image is copied
into the public repository. The review server binds only to `127.0.0.1` and
persists APPROVE, REJECT or DEFER decisions in SQLite. Uninstall removes the
user service definition but intentionally preserves state, logs, reports and
the installed code.

`tk-worker gaps` writes a private JSON coverage report under the worker's
reports directory. It counts roster entries with no matching frame carrying a
non-empty Tubi full-episode timecode; it copies existing status metadata and
does not infer priority. The daily scheduler refreshes this report
idempotently.

The generated `systemd --user` unit starts the worker with the user's session.
Running it after logout requires systemd linger; this tool does not enable
linger or alter administrator-managed settings.
