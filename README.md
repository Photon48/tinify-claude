<p align="center">
  <img src="assets/banner.svg" alt="tinify-claude: shrink a Claude Code session down to the conversation" width="100%">
</p>

<p align="center">
  Type <code>/tinify-claude</code> in a long <a href="https://claude.com/claude-code">Claude Code</a> session.<br>
  It closes, drops everything except what was said, and reopens on the tiny copy.
</p>

<p align="center">
  <img src="assets/demo.gif" alt="The terminal animation: tool work dissolves out of the session and the token count runs down" width="720">
  <br><sub>Recorded on a made-up sample session.</sub>
</p>

## Why

Long sessions fill up with tool calls, file dumps and thinking. Most of that
was only needed in the moment, but it rides along in the context on every turn.

tinify-claude makes a copy of the session that keeps every prompt and every
reply **word for word** and leaves the rest behind. Nothing is summarised or
rewritten, no model is involved, and the original session is never touched.

How much it saves depends on how tool-heavy the session is. One long working
session went from 419k tokens to about 47k.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/Photon48/tinify-claude/main/install.sh | bash
```

Then open a new terminal. That's it.

<details>
<summary>Or clone it yourself</summary>

```sh
git clone https://github.com/Photon48/tinify-claude.git
cd tinify-claude
./install.sh
```

</details>

**Needs:** [Claude Code](https://claude.com/claude-code), `bash`, `jq`, and
`python3` for the animation (without it you get the same numbers as text).

## Use

In any Claude Code session:

```
/tinify-claude
```

1. The session closes.
2. A few seconds of animation show what is being dropped and what it saves.
3. Claude Code opens again on the tiny copy, with the options you started it with
   (model, permission mode and so on).

To go back to the full session: `claude --resume <original id>` (Claude Code
prints the id when it closes).

You can also run it from a shell, without the restart:

```sh
tinify-claude                  # newest session in this folder
tinify-claude --session <id>   # a specific one
```

## What stays, what goes

| Stays, word for word | Goes |
|---|---|
| Your prompts | Tool calls and their results |
| Claude's written replies | Thinking |
| | Pasted images |
| | Abandoned retries and edited messages |
| | Claude Code's internal bookkeeping records |

The trade-off is simple: the copy remembers everything that was **said** and
nothing that was **seen**. File contents and command output are gone unless
Claude quoted them in a reply, so it may need to re-read a file it had open.

## How it works

Nothing running inside a Claude Code session can start a new one in your
terminal, so the restart is done from the outside, with ordinary process rules:

1. The installer adds a small shell function around `claude`. It starts the
   real `claude` and waits for it to exit.
2. `/tinify-claude` notes the session id and asks Claude Code to exit.
3. The function, now alone in the terminal, makes the copy, plays the
   animation and runs `claude --resume <new id>`.

Every other use of `claude` passes straight through, with the same arguments
and exit status.

The copy itself is one pass over the session's transcript with `jq`: follow
the live thread of the conversation, keep the text, re-link what's left so it
resumes as a normal session.

## What the installer touches

Everything stays inside your home folder. No `sudo`, no background process,
no network access after the download, no telemetry.

| Where | What |
|---|---|
| `~/.tinify-claude` | the files (only when installed with the one-liner) |
| `~/.claude/skills/tinify-claude` | a link to them: this is the slash command |
| `~/.zshrc`, `~/.bashrc` | one line each, ending in `# tinify-claude` |

Your transcripts never leave your machine. Copies are written next to the
originals, readable only by you.

**Uninstall:** `~/.tinify-claude/install.sh --remove` (or `./install.sh --remove`
in your clone), then delete the folder.

## Good to know

- **Open a new terminal after installing.** A session started before the shell
  function was loaded can't restart itself. There, `/tinify-claude` still makes
  the copy and gives you a `/resume <id>` line to type.
- **The "after" token figure is an estimate**: what every session in that
  folder starts with, plus the kept text at 2.5 characters per token. The
  "before" figure is read from the session's own usage records.
- **Small sessions** (under 5% to save) get a short summary instead of the
  animation.
- `TINIFY_NO_ANIMATION=1` turns the motion off. Any key skips it.
- Built and tested on macOS with zsh and bash. It is written to run on Linux
  too, but has not been tested there yet.
- Claude Code's transcript format is internal and can change between
  versions. This was built against 2.1.337 to 2.1.339.

## Credits

The idea and the stripping logic come from the digest feature in
[lemux](https://github.com/Photon48/lemux).

## License

[MIT](LICENSE)
