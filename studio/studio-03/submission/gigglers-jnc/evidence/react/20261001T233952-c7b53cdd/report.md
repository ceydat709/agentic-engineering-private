## Compaction in Codex CLI and OpenClaw

**Sources and currency.** Codex details are based on the OpenAI `codex` repository’s `main` branch (commit/version and publish date were **not exposed by the retrieved primary source**), plus issues #48616 and #16033; accessed **2026-10-01**. OpenClaw details are from its official “Compaction” documentation (release/version and publish date were **not exposed**); accessed **2026-10-01**.

### Codex CLI

Codex supports manual `/compact` and automatic compaction. Automatic compaction is controlled by `model_auto_compact_token_limit`, resolved against the selected model and context window and potentially clamped. The resolved value is not generally exposed through the app-server protocol; issue #48616 says it may depend on model limits, output reservations, configuration, and token-counting scope. Thus, no single universal percentage or token threshold is supported by the sources. [Codex issue #48616](https://github.com/openai/codex/issues/48616)

The implementation in `codex-rs/core/src/compact.rs` and `core/templates/compact/` uses an LLM-generated compaction/handoff summary and then supplies that summary in a new context with handoff framing. The retrieved primary source supports this overall mechanism, but does **not** specify a complete authoritative list of what semantic facts, tool outputs, files, or instructions are guaranteed to survive. [Codex source](https://github.com/openai/codex/tree/main/codex-rs/core)

The sources also do **not** establish whether discarded context remains in a durable local transcript, the exact resume format, or identical behavior across interactive and `exec` sessions. Issue #16033 reports a case where automatic compaction failed in headless `exec` mode, so production behavior may be version- or mode-dependent. [Issue #16033](https://github.com/openai/codex/issues/16033)

### OpenClaw

OpenClaw automatically compacts when nearing the model context limit and also after a context-overflow error, then retries. `/compact` forces compaction and accepts focus instructions. [OpenClaw documentation](https://docs.openclaw.ai/concepts/compaction)

Older history is summarized while a recent tail is retained; the documented default `keepRecentTokens` is 20,000. Tool calls remain paired with matching `toolResult` entries. Image pixels are not provided to the built-in summarizer and are represented by omission markers. Before compaction, OpenClaw reminds the agent to save important durable information to memory files.

Unlike Codex’s unsupported transcript details, OpenClaw explicitly states that the full conversation remains on disk and that compaction changes only the model-visible context. A persisted compaction entry records the summary and metadata, enabling continued persistent Gateway sessions. Backend-specific exceptions and future-version differences remain possible.
