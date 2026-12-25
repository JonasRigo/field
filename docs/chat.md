# Local conversations

[Overview](../README.md) · [Phone handbook](phone.md) · [Architecture](architecture.md)

In native Termux, run `field chat`. To start in a different conversation, run `field chat --room travel`. The current room is shown on the bottom bar. Press Tab for command completion. Ctrl+C cancels the current input or request. Ctrl+D leaves chat.

| In chat | Effect |
|---|---|
| `/wiki Why does a compass point north?` | Show local passages first and request a detailed cited explanation |
| `/search magnetism` | Read sources without inference or a saved chat turn |
| `/calc (17.5 * 4) / 2` | Evaluate arithmetic directly |
| `/py sum(i*i for i in range(10))` | Run an isolated Python snippet |
| `/py` | Enter multiple lines, then a single dot on its own line |
| `/room study` | Create or resume a separate conversation |
| `/history` | Show the last ten exchanges in this room |
| `/forget yes` | Delete this room's saved turns and search index entries |
| `/help` or `/quit` | Show available commands or leave |

Ordinary text uses the local model to answer conversationally, generate code, or select a tool. Plain numeric expressions go directly to the calculator. Explicit commands avoid the model selection call. A wiki follow-up can use remembered context to phrase a fresh question. Only the retrieved passages are used for cited synthesis. For guaranteed evidence retrieval use /wiki. Conversation replies can contain mistakes and do not have the same citation checks. For an urgent situation use the independent field emergency command.

## Privacy and context

Chat is opt-in. User prompts, generated replies, tool results and code in completed chat turns are stored unencrypted in /work/state/field.db under Termux private storage. A saved wiki turn includes the answer and source IDs. Raw passages stay in the separate source cache. The two most recent turns appear on reopening a room. Rooms organize conversations. They share the same access permissions. Deleting a room does not erase terminal scrollback, independent backups or the source cache. Use `field clear-cache` to remove cached locators. One-off field ask and search commands keep their previous no-chat-history behavior.

Field serializes Pydantic AI message pairs. SQLite FTS5 retrieves up to five keyword matches, merged with two recent exchanges in chronological order. Pydantic AI ProcessHistory removes whole older exchanges to fit 3600 characters. Measured template token counts enforce the final input ceiling. This is extractive compaction. It makes no extra inference request and leaves the full saved history available for later searches. Long code blocks and indirect references may not be recalled.

## Local execution and limits

Pydantic AI dispatches validated tools through a FunctionModel adapter to Field's existing authenticated loopback client. Each turn allows at most one tool invocation. Chat needs no remote provider or cloud credentials. Automatic tool selection may take longer than using a slash command directly. A chat session may start llama-server inside its own guest login. A later invocation can restart it if the guest closes.

Python uses Pydantic Monty with no host callbacks for files, networking or commands. Each snippet starts fresh. It supports a Python subset, with a 4096-character input limit, one second interpreter budget, approximately 4 MB interpreter allocation limit, bounded recursion and 4000 characters of captured output. Use conversation to ask for code in other languages. Only Python snippets can run. Calculator syntax uses `**` for powers.

Wikipedia synthesis now uses up to three complete passages and four claims, with a 440-token generation ceiling. The inference deadline is 210 seconds for longer answers. The supervisor allows at least 220 seconds of inactivity. Unsupported claims may be omitted and original passages remain visible on failure. Always check the source text.
