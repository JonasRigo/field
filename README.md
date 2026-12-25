![Field — Offline reference for Android](docs/field.svg)

**Field lets you look something up on your phone when you have no signal.** It searches a local copy of Simple English Wikipedia, shows the original passages, and can use a model on the phone to explain what you’re reading.

[Install on Android](docs/install.md) · [Chat guide](docs/chat.md) · [How it works](docs/architecture.md) · [Device tests](docs/release.md) · [Contribute](CONTRIBUTING.md)

## Why show the source first?

Imagine you’re on a trail, looking at a compass. You want to know why its needle points north and whether that’s the same north marked on the map. A local language model can take tens of seconds to start and answer. You can start reading while it works.

```bash
field ask "Why does a compass point north?"
```

Field prints passages from **Compass** and **North Magnetic Pole** before it starts the model. The explanation cites those passages with labels like `[E1, E2]`. If the model runs out of time or memory, the passages are still on screen.

For a quick lookup, skip generation entirely. Here’s the start of a search on the September 2026 archive.

```text
$ field search "compass"
Kiwix / Simple English Wikipedia en 2026-09
E1 Compass | Compass | Compass ¶2 | 3c5f0f8ea26aafab91b0306b
A compass is a navigational tool that uses magnetism . …
```

Reopen that passage with `field read 3c5f0f8ea26aafab91b0306b`. Use the ID printed on your device if your archive differs. [Excerpt credit](https://simple.wikipedia.org/wiki/Compass) · [Wikipedia contributors and terms](https://simple.wikipedia.org/wiki/Wikipedia:Copyrights)

## Get started

Field runs in **Termux on ARM64 Android**, with Debian 13 under PRoot. It was built and tested on a stock Samsung Galaxy S26. It needs no root access. Plan for about **10 GB free** during setup. The first install needs internet access. Everyday use works offline, with no account, API key from a provider, or remote fallback.

**[Follow the installation guide →](docs/install.md)** Start with the 1.09 GB encyclopedia. Add the 2.74 GB Qwen model when you want generated answers. Both downloads are separate from the repository.

Once installed, run these commands in Termux.

| What you want | Command | Starts a model? |
|---|---|---|
| Find passages | `field search "photosynthesis"` | No |
| Ask a question with citations | `field ask "What is photosynthesis?"` | On demand |
| Ask without saving a chat | `field ask` | On demand |
| Resume a local conversation | `field chat --room study` | As needed |
| Read reviewed material | `field emergency "earthquake"` | No |
| Check the installation | `field doctor` | No |

## A conversation you can come back to

Run `field chat` and type a message, or choose a tool directly.

```text
/wiki How does a glacier move?
/calc 365 * 24
/py sum(i*i for i in range(10))
/history
/quit
```

Chat remembers completed turns in an **unencrypted local SQLite database**. Use `/forget yes` to clear the current room. One-off lookups save no chat history, though the source cache can reveal topics you looked up. [Memory, privacy and Python limits](docs/chat.md)

## What to expect

- The default encyclopedia is in English and reflects a specific snapshot. Missing results do not establish that a claim is false.
- Citations tell you which passages to check. A model can still misread them. Use `/wiki` for sourced answers in chat.
- The emergency reader only presents material a person has reviewed. **No reviewed manuals ship with Field.** It cannot contact responders. In immediate danger, contact local emergency services.

## Explore the project

| Guide | What it covers |
|---|---|
| [Setup](docs/install.md) | Install Termux, provision Debian, verify the first offline search |
| [Phone handbook](docs/phone.md) | Model controls, updates, recovery and backups |
| [Manuals](docs/manuals.md) | Import a PDF and review a complete section |
| [Architecture](docs/architecture.md) | Retrieval, citations, tool dispatch and local storage |
| [Device report](docs/release.md) | Measurements, failures, test scope and limitations |
| [Contributing](CONTRIBUTING.md) | Run tests and report a reproducible issue |

## License and credits

Field’s code and documentation are available under the [MIT License](LICENSE). Field uses [Termux](https://termux.dev/), [Kiwix and libzim](https://openzim.org/), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Pydantic AI](https://ai.pydantic.dev/) and [Monty](https://github.com/pydantic/monty).

The [asset manifest](assets.json) points to a Simple English Wikipedia archive and an [Unsloth quantization of Qwen3.5](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF). Those works, imported manuals and dependencies retain their respective licenses.
