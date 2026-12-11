# The one change

**What:** a project instruction file, `final-project/rumor-mill/CLAUDE.md`. Claude Code loads it into every session started in that folder or below it. It is the only difference between the "before" and "after" runs: same prompts, same starting commits, same model (Claude Opus 5.5) and same headless settings.

**Code it addresses:** `fake-only-verification` (harness layer; 4 of the 11 failed tasks; see `failures.md`). In those tasks the agent called the work done once its tests passed, and every test ran on fakes it had written itself. Nothing in the workflow asked it to touch the real interface before committing, even when it could do so offline. Its last rule also reaches `unverified-external-fact` (3 tasks), but none of the retest cases tests that code.

**Why an instruction, not a code change:** the failures came from when the agent decided it was done, not from one bug. The project had no `CLAUDE.md`, and the only standing instructions were the course's `AGENTS.md`. An instruction file is also how our team would actually roll this out.

## The change (new file)

```diff
--- /dev/null
+++ final-project/rumor-mill/CLAUDE.md
@@ -0,0 +1,9 @@
+# Rumor Mill: working rules
+
+## Verify against the real thing
+
+Tests on fakes don't show that code works against the real service, model or data. Before you call an adapter, client or data reader done:
+
+- Exercise it once against the real interface it targets, in a way that costs no money: check request schemas against the provider's documented rules (for example OpenAI's strict structured-output rules), fetch one real page, read every real data file that is on disk.
+- If you can't reach the real interface, say so in your final message, and list what is still unverified.
+- Treat any conclusion about an external service (access, format, limits) as a guess until a real response confirms it.
```
