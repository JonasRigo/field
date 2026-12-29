# Conversations and research

[Overview](../README.md) · [Phone handbook](phone.md) · [Architecture](architecture.md)

In native Termux, run `field chat`. To start in a different conversation, run `field chat --room travel`. The prompt shows the current room and mode, even on a narrow phone screen. Press Tab for command completion. Ctrl+C cancels the current input or request. Ctrl+D leaves chat.

| In chat | Effect |
|---|---|
| `/wiki Why does a compass point north?` | Show local passages first and request a detailed cited explanation |
| `/search magnetism` | Read sources without inference or a saved chat turn |
| `/calc (17.5 * 4) / 2` | Evaluate arithmetic directly |
| `/py sum(i*i for i in range(10))` | Run an isolated Python snippet |
| `/py` | Enter multiple lines, then a single dot on its own line |
| `/rooms` | List rooms. The star marks the active room. |
| `/room -` | Return to the previous room |
| `/discuss` | Keep talking and calculating without searching |
| `/auto` | Leave discussion and allow automatic local tool selection |
| `/calc ans*2` | Double this room’s last numeric calculator result |
| `/calc double that amount` | Ask the local model to resolve the expression from context |
| `/web question` | Start [paid research](#optional-web-research) or search again in the active thread |
| `/offline` | Leave paid research and continue locally with a short recap |
| `/resume` | Reopen this room’s latest paid thread. The next plain message costs credits. |
| `/save` | Index the most recent complete answer in the active research thread as an unverified note |
| `/save text` | Save your own note locally in either mode |
| `/recall topic` | Leave online mode and find saved excerpts and notes in this room |
| `/room study` | Create or resume a separate conversation |
| `/history` | Show up to ten full exchanges from the active research thread or local conversation |
| `/forget yes` | Delete this room's saved turns and search index entries |
| `/help` or `/quit` | Show available commands or leave |

In local mode, ordinary text uses the local model to answer conversationally, generate code, or select a tool. Plain numeric expressions go directly to the calculator. After a successful Wikipedia search, the room switches to discussion. The local model can see the retrieved passages and use the calculator. It cannot initiate a new lookup in discussion mode. Ask follow-ups in ordinary language. Use /wiki with a new standalone query or /auto to change topics. The room keeps its mode and last passages across sessions. Only the retrieved passages are used for cited synthesis. For guaranteed evidence retrieval use /wiki. Conversation replies can contain mistakes and do not have the same citation checks. For an urgent situation use the independent field emergency command.

## Privacy and context

Chat is opt-in. User prompts, generated replies, tool results and code in completed chat turns are stored unencrypted in /work/state/field.db under Termux private storage. A saved wiki turn includes the answer and source IDs. Raw passages stay in the separate source cache. Reopening a room shows a short recap and the last calculator result, if available. Rooms organize conversations. They share the same access permissions. Deleting a room does not erase terminal scrollback, independent backups or the source cache. Use `field clear-cache` to remove cached locators. One-off field ask and search commands keep their previous no-chat-history behavior.

### What Qwen sees when you come back

Field saves full local exchanges in SQLite. For each local chat turn, it combines the latest exchange with at most one older match ranked by SQLite FTS5. Pydantic AI shortens these pairs to **1,000 characters total**. Field picks text near the sentence that best matches the new question. It keeps the last calculator result separately. Up to two reference excerpts of 640 characters each can accompany the question. The final prompt still has to fit the measured token budget. The separate cited Wikipedia workflow uses its own passage budget.

After research, the local conversation starts from the research topic, last question and a short extract of the last answer or source. The first local reply skips earlier local turns from before that research. This recap is unverified and can miss details. Use `/recall topic` for the underlying passages, `/auto` to clear the focus, or `/resume` for the larger model. Building a recap requires no network request or extra generation.

## Local execution and limits

Pydantic AI dispatches validated tools through a FunctionModel adapter to Field's existing authenticated loopback client. Each turn allows at most one tool invocation. Chat needs no remote provider or cloud credentials. Automatic tool selection may take longer than using a slash command directly. A chat session may start llama-server inside its own guest login. A later invocation can restart it if the guest closes.

Python uses Pydantic Monty with no host callbacks for files, networking or commands. Each snippet starts fresh. It supports a Python subset, with a 4096-character input limit, one second interpreter budget, approximately 4 MB interpreter allocation limit, bounded recursion and 4000 characters of captured output. Use conversation to ask for code in other languages. Only Python snippets can run. Calculator syntax uses `**` for powers.

Wikipedia synthesis now uses up to three complete passages and five claims, with a 700-token generation ceiling. The inference deadline is 300 seconds for longer answers. The supervisor allows at least 310 seconds of inactivity. Unsupported claims may be omitted and original passages remain visible on failure. Always check the source text.

## Optional web research

Every chat opens offline. Start a research thread with `/web question`. **While the prompt shows `ONLINE $`, each ordinary message goes to OpenRouter and can cost credits.** Follow-ups use the same configured model. Only another `/web question` requests a new [web search](https://openrouter.ai/docs/guides/features/plugins/web-search), which can add search charges. Ask the model to explain a step, compare findings or write a self-contained note before saving.

Each request includes your question and instructions. Follow-ups include up to 12 recent exchanges from that research thread, bounded to 48,000 characters of history including selected provider excerpts. Older details can drop out. Local chat, calculator and Python turns, manual notes, and the local library stay on the phone.

Use `/offline` to stop paid follow-ups. Switching rooms, restarting chat, clearing the key, or using `/auto`, `/discuss`, `/wiki`, `/search` or `/recall` also exits online mode. Explicit `/calc` and `/py` run locally and leave the current mode in place. A failed follow-up leaves the thread active and does not trigger a retry or a local model call. From offline mode, `/web question` starts a fresh thread. Use `/resume` to reopen the latest thread in this room without making a request. One-off searches made before thread support remain available through their saved excerpts.

For a new installation, run `bash /work/app/scripts/setup-embeddings.sh` **in Debian** with internet access. This installs the CPU runtime, tokenizer and a pinned [quantized MiniLM model](https://huggingface.co/Xenova/all-MiniLM-L6-v2) and tests the local encoder. The model and tokenizer total about 24 MB. Python packages need additional space.

In Termux start `field chat`, then use these commands one at a time.

```text
/room glaciers
/key
/web How fast do glaciers flow?
Why does the speed change with the seasons?
/web Find measured seasonal speeds for one glacier.
Write a short note with the measurements, units and sources.
/save
/offline
/recall seasonal glacier speeds
/key status
```

Enter the key only at the masked prompt after `/key`. Field saves the key across restarts in `/work/state/openrouter.key`, a plaintext file with mode 0600 in the private state directory. All rooms share the key. Use `/key status` to check the source without printing the secret, `/key session` for a temporary override, or `/key clear` to remove both saved and session keys. An existing OPENROUTER_API_KEY environment value acts as a fallback. Blank input leaves the previous key unchanged. Clearing a room does not remove credentials. The default is `mistralai/mistral-5-flash`. Set FIELD_OPENROUTER_MODEL in the Debian process to select a different OpenRouter model ID.

The Exa search plugin supplies source excerpts when available. Field splits these into overlapping chunks, computes 384-dimensional embeddings on the phone and stores them with URLs, titles and retrieval dates in SQLite. A response without usable citation text adds no web passages. Field does not crawl page links or silently refresh results.

Generated answers stay in the research transcript unless you choose `/save`. Saved model text carries an **unverified** label. If the answer was incomplete, use `/save text` for a passage you have checked. Manual notes are labeled separately. In automatic mode or when returning from research, Field looks for strong local matches to your question. Use `/recall topic` to see up to three matching pages or notes and discuss them locally. Matches are ranked by cosine similarity.

Saved passages, notes and embeddings belong to one room. `/forget yes` deletes the current room’s local and research turns, indexed material, active reference and calculator value. The room name remains available.

### Web troubleshooting

The Android warning about GPU discovery under `/sys/class/drm` can appear when ONNX Runtime loads. Field runs MiniLM on the CPU. No GPU permission is required.

The default model uses low reasoning effort and a 4,096-token completion budget. A longer response can cost more. If the provider reaches its token limit, Field labels partial text and still indexes usable citation excerpts. If there is no text or source material, try a narrower question. Field does not automatically retry a paid request.
