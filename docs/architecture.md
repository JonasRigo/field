# How Field answers a question

[Overview](../README.md) · [Chat guide](chat.md) · [Test report](release.md)

Field has two entry points into the same local archive. `field ask` follows a fixed retrieval sequence. `field chat` can first use a model to decide whether to call that sequence as a tool.

```mermaid
flowchart TD
    A["Termux · field"] --> B["Debian · Python CLI"]
    B --> C["Search or ask"]
    B --> D["Chat room"]
    B --> E["Emergency reader"]
    D <--> M[("SQLite · room history")]
    D --> F["Pydantic AI · one tool per turn"]
    F -->|wiki_search| C
    F -->|calculator or python_snippet| G["Monty · isolated Python"]
    E --> H["Reviewed sections · SQLite FTS5"]
    E -->|Background only| I
    C --> I["libzim · Wikipedia search"]
    I --> J["Extract and rank passages"]
    J --> K["Print sources and cache locators"]
    K -->|Ask and wiki_search only| L["Local llama.cpp · cited synthesis"]
    L --> N["Validate and display claims"]
```

## From archive to passage

[The launcher](../bin/field) forwards arguments into the mounted Debian guest. [The controller](../src/field/controller.py) handles input limits, emergency routing and source display. [The reader](../src/field/zim_reader.py) tries exact titles and the embedded full-text index, then reads up to five entries per attempt. It follows redirects with a cycle guard and strips navigation, scripts and references from HTML.

[Ranking](../src/field/ranking.py) scores complete blocks using BM25 with title and heading signals. The controller can retry a simplified query once. It displays up to three passages and flushes the first one before checking the model. The SQLite locator cache stores the displayed blocks so `field read` can reopen them.

| Identifier | Scope | Example |
|---|---|---|
| Source ID | Archive digest, article path and block position | `3c5f0f8ea26aafab91b0306b` |
| Citation alias | One response, in display order | `E1` |
| Chat room | Saved exchanges in one local installation | `study` |

## From passage to explanation

[Context assembly](../src/field/context.py) asks the running server to apply its chat template and tokenize the result. The 4,096-token slot allows at most 3,100 input tokens. If necessary, Field removes the lowest-ranked whole excerpt and counts again. When counting fails or no complete excerpt fits, the original text remains available.

[Inference](../src/field/inference.py) requests a structured answer with up to four claims and a 440-token output cap. [Validation](../src/field/validation.py) checks the schema, source aliases, generated references, numbers and vocabulary overlap. Individual unsupported claims can be dropped. A valid alias alone cannot establish that the claim is true.

[The supervisor](../src/field/server.py) starts the native Android server on `127.0.0.1:8080` with a private key, one slot and CPU inference. A private FIFO lets the native launcher start a separate guest login for one-off requests. Chat can start a server inside its own guest. Search, read and the explicit emergency reader never initiate generation.

## Chat and persistence

[Chat](../src/field/chat.py) uses a Pydantic AI FunctionModel adapter and registered tools. Slash commands bypass model selection. Natural-language requests can use a local routing call before a tool runs. Direct conversation can generate an uncited answer.

[Memory](../src/field/memory.py) stores serialized user and assistant messages plus a room-filtered FTS5 index. The history processor selects whole turns and measures the final prompt against the server’s token budget. [Computing](../src/field/computing.py) runs short Python snippets in a fresh Monty interpreter. See [privacy and limits](chat.md#privacy-and-context).

## Where downloads occur

Package installation and [asset provisioning](../src/field/assets.py) are explicit setup operations. The [manifest](../assets.json) records the source URL, digest, expected size and provenance for each asset. The routine inference client uses numeric loopback and has no remote provider fallback. See [security boundaries](../SECURITY.md).
