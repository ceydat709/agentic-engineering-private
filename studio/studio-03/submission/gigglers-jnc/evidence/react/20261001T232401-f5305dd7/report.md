## Compaction comparison

**Scope/date.** This compares the OpenAI Codex repository’s current `main` source (retrieved 21 February 2025; exact CLI release/commit was not supplied) with OpenClaw’s current online documentation (retrieved the same date; documentation does not expose a clear version in the extracted page). Behavior may therefore differ by release.

| Aspect | Codex CLI | OpenClaw |
|---|---|---|
| **Triggers** | Automatic compaction is implemented in `compact.rs` as an `Auto` operation; the CLI also supports manual compaction. Automatic behavior is governed by the configured context/token window, though the exact threshold is defined elsewhere in the repository/configuration rather than in the extracted section. | Auto-compaction is enabled by default when the session nears the model context limit, and also after provider context-overflow errors, followed by retry. `/compact` forces it manually; a focus instruction may be supplied. It can be disabled for proactive threshold compaction, but overflow recovery and manual compaction remain available. |
| **What is summarized/preserved** | The source invokes a configurable compaction prompt or the built-in summarization prompt, then creates a replacement history/checkpoint. It distinguishes pre-turn/manual from mid-turn compaction: initial context is normally re-injected for mid-turn compaction, while manual/pre-turn replacement clears it so the next turn re-injects it. The source defines a 20,000-token maximum for the synthesized compacting user message. | Older messages become a summary while a recent unsummarized tail is retained (`keepRecentTokens` defaults to 20,000). Tool calls remain paired with their `toolResult`; split points are moved to preserve that invariant. Before compaction, the agent is reminded to save durable notes to memory files. Text is summarized; image pixels are not, and omission markers are inserted. Safeguard mode validates required headings, pending asks, and exact identifiers before writing. |
| **Persistence/session effects** | Codex persists a compaction checkpoint and replacement history; the source explicitly says live and persisted histories are kept identical. The original transcript/session machinery remains the authoritative persistence layer. | The full conversation remains on disk; compaction changes only the context sent on subsequent turns. A persisted compaction entry/checkpoint records the summary and metadata. Cancellation does not roll back a completed compaction. |

**Important unknowns.** Codex’s exact automatic threshold, summary schema/content requirements, and differences between local/model/API compaction paths are not established by the cited excerpt. OpenClaw’s exact release, provider-specific checkpoint formats, and whether every backend follows the built-in runtime’s policy are likewise unsupported here; its docs explicitly say native/generic runtimes may retain their own policies.

**Sources**

- OpenAI Codex, `codex-rs/core/src/compact.rs`, current `main`: https://github.com/openai/codex/blob/main/codex-rs/core/src/compact.rs  
- OpenClaw, “Compaction,” current documentation: https://docs.openclaw.ai/concepts/compaction
