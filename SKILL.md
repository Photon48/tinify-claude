---
name: tinify-claude
description: Close this session and reopen Claude Code on a tiny copy of it (prompts and replies only, no tool work)
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_SKILL_DIR}/tinify-claude" *)
---

!`"${CLAUDE_SKILL_DIR}/tinify-claude" --in-session --session "${CLAUDE_SESSION_ID}"`

You are only reading this because this Claude Code session could not close and reopen itself; the output above says why. Reply in three short lines and nothing more. Do not run any tools.

1. First, the reason it did not restart and the `to fix` line, in plain words.
2. Then the context saving (or that the session is still small); the report opened in the browser.
3. Then: type `/resume <the new id>` to move into the tiny copy now.

If the output is an error, show the error as it is.
