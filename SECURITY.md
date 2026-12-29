# Security and privacy

Field runs in Termux’s Android app environment. PRoot shares the app’s permissions. Treat any code you run inside the guest as having access to the files available to Termux.

## Data on the phone

- **Chat** stores completed messages, responses and code in plain text or serialized form in `~/field/state/field.db`, including a searchable index. Rooms separate conversations within the same database. Anyone who can read the database can read all rooms.
- **One-off lookups** do not write chat history. Questions passed as shell arguments can appear in history. Bare `field ask` uses hidden input. Cached passages can reveal topics even without the question.
- **Deletion** with `/forget yes` removes the current room’s records. `field clear-cache` removes cached source locators. Neither command guarantees forensic erasure or removes backups and terminal scrollback.
- **Credentials** for the local server live under `~/field/state`. Keep that directory private. Never publish its contents, including `api.key` or `server.json`.

## Execution boundaries

Installation and asset downloads use the internet. Routine inference uses an authenticated local server bound to `127.0.0.1:8080`. Keep the server on loopback. Do not expose it through a public interface or tunnel. Other local apps may be able to reach the port.

Field treats retrieved material as untrusted text. A language model can still produce misleading answers or unsafe code. Check generated code before using it elsewhere. The Python tool runs a limited Monty interpreter with no filesystem mounts, networking or shell callbacks. Avoid entering secrets.

Keep independent copies of critical references. Field cannot dispatch help or verify current emergency guidance.

## Reporting a concern

If the repository offers **Security → Report a vulnerability**, use that private channel. Otherwise, ask the maintainer for a private reporting channel without posting exploit details or personal data. Include affected versions, impact and a minimal example using invented data. Never attach a real database, credentials, private manual or chat transcript.

## Optional online research

The `/web` command starts paid research with OpenRouter and its model and search providers. **While the prompt shows `ONLINE $`, plain messages and recent research history go to OpenRouter.** Each `/web` also enables search. Use `/offline` before entering private material. Switching rooms and restarting chat return to local operation. Only `/resume` reopens a saved thread. Local chat history and indexed notes stay on the device. Clearing local data cannot erase copies retained by providers.

Avoid sensitive data. Use the masked `/key` prompt, never a command containing a key. The key persists as plaintext in `~/field/state/openrouter.key` (0600). Processes running under the same Termux account can read it. Use `/key session` to avoid writing a new key to disk. Use `/key clear` to delete the saved file and session override. This does not revoke the credential at OpenRouter or remove environment variables. The offline Python tool and local model cannot select web search automatically. Web results are untrusted. Research transcripts, notes, saved excerpts, URLs and local embeddings are unencrypted and removed with the room history.
