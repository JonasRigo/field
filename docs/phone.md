# Phone handbook

[Install](install.md) · [Chat and memory](chat.md) · [Manual review](manuals.md) · [Device report](release.md)

## Daily use

Run these commands in **native Termux**, from any directory.

| Command | What it does |
|---|---|
| `field search "glacier"` | Show up to three complete passages |
| `field ask --sources-only "glacier"` | Use the same retrieval path without generation |
| `field read ID` | Reopen a cached passage or reviewed section |
| `field ask` | Prompt without echo or a question in shell history |
| `field ask "How does a glacier move?"` | Show sources and request a cited explanation |
| `field chat --room study` | Resume a saved conversation |
| `field emergency "earthquake"` | Search reviewed sections with generation disabled |
| `field doctor` | Inspect paths, packages, archive index and model status |
| `field verify` | Read and hash both assets and check database integrity |
| `field clear-cache` | Delete cached Wikipedia passages and their locators |

Use short English keywords if a question gets no results. Put a phrase inside double quotes to require it, for example `field search '"magnetic field"'`. If a cached ID goes missing after clearing the cache, repeat the search on the same archive. The ID depends on the archive digest, path and block position. Chat history is separate.

## Model controls

An ordinary `ask` can start the model after showing evidence. `field model stop` releases memory. Use `--sources-only` to keep the next question from restarting it.

```bash
field model status
field model start
field model stop
```

To choose a thread count or disable automatic startup, edit `~/field/state/settings.json` in Termux. If the file is absent, defaults apply. This example opts into manual startup.

```json
{
  "threads": 6,
  "idle": 300,
  "auto": false
}
```

Supported thread counts are 2, 4 and 6. The idle setting accepts 30–1800 seconds, with an effective minimum of 310 seconds to protect longer generations. Stop and start the model after editing settings. Use Ctrl+C to cancel a command.

## Recovery

| Symptom | First action |
|---|---|
| `field` is missing | In Termux, run `cd ~/field/app` and `bash scripts/bootstrap-termux.sh`. |
| `/work/app` is missing | Exit Debian and repeat the [login with the bind mount](install.md#3-install-wikipedia). |
| Server executable missing in Debian | Check `command -v llama-server` in native Termux. Use the standard guest login with Termux paths available. Search still works independently. |
| Port 8080 occupied | Identify and close the conflicting service yourself. Field refuses to stop an unrelated process. |
| Slow generation or low memory | Run `field model stop` and use search. Try `field model foreground` in a separate Termux session to diagnose startup. |
| Downloads interrupted | Run the same fetch command again. The downloader resumes partial files when supported by the server. |
| Hash mismatch or unreadable archive | Keep the prior verified file. Check [the manifest](../assets.json) against the publisher, move only the damaged download aside and retry. Never bypass verification. |
| Screen lock interrupted a session | Reopen Termux and check `field doctor`. Test a source-only question before restarting inference. |

## Updates

From **Termux**, check for local changes before updating a Git checkout. Back up your private data separately.

```bash
cd "$HOME/field/app"
git status --short
git pull --ff-only
bash scripts/bootstrap-termux.sh
```

If the launcher changed, the installer refuses to overwrite a different file. Inspect `diff -u "$PREFIX/bin/field" bin/field`. Once you have confirmed it is an older Field launcher and saved any changes, replace it with `install -m 700 bin/field "$PREFIX/bin/field"`.

Updating code does not download assets. For asset updates, use distinct versioned filenames and publisher hashes in the manifest. Re-run only the relevant [activation step](install.md). The downloader probes a staged file before renaming it and updating the database. Keep old files until the new version works. To roll back, restore the previous manifest and activate that version again.

## Backups

Clearing Termux app storage can remove the guest and the entire project. Back up private material separately in a location you trust. Never put `state` or personal manuals in a public Git repository.

For a **source-only** archive, run this inside Debian. The destination directory must already exist and be writable. Android Downloads requires shared-storage access.

```bash
bash /work/app/scripts/backup.sh /sdcard/Download
```

Save the printed checksum separately. Verify it before restoring. Extract the archive into an empty `~/field/app` directory in Termux and resume [setup](install.md#2-get-the-code) at the bootstrap step. This backup excludes the database, chat, assets, credentials, local planning notes and Git history.
