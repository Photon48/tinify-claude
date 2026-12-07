#!/usr/bin/env bash
# tinify-claude installer. Run it from a checkout, or straight from the web:
#
#   curl -fsSL https://raw.githubusercontent.com/Photon48/tinify-claude/main/install.sh | bash
#
# What it does, all inside your home folder and without sudo:
#   1. gets the files     — uses the checkout it is run from, else clones to ~/.tinify-claude
#   2. the slash command  — links the folder to ~/.claude/skills/tinify-claude
#   3. the shell hook     — adds one line to ~/.zshrc and ~/.bashrc that sources shell.sh
#
# Safe to re-run (it updates in place). To undo:  install.sh --remove
set -euo pipefail

REPO="${TINIFY_CLAUDE_REPO:-https://github.com/Photon48/tinify-claude.git}"
DEST="${TINIFY_CLAUDE_HOME:-$HOME/.tinify-claude}"
MARK="# tinify-claude"

say() { printf '%s\n' "$*"; }
die() { printf 'tinify-claude: %s\n' "$*" >&2; exit 1; }

rc_files() { # the rc files of the shells the hook supports, existing ones first
  local z="${ZDOTDIR:-$HOME}/.zshrc" b="$HOME/.bashrc" found=0
  [[ -f "$z" ]] && { say "$z"; found=1; }
  [[ -f "$b" ]] && { say "$b"; found=1; }
  # neither exists yet: make one for the login shell
  ((found)) || case "${SHELL:-}" in */bash) say "$b" ;; *) say "$z" ;; esac
}

unhook() { # rc — take our line back out, keeping the file itself (it may be a symlink)
  [[ -f "$1" ]] && grep -q "$MARK\$" "$1" || return 0
  local tmp
  tmp=$(mktemp "${TMPDIR:-/tmp}/tinify-rc.XXXXXX")
  grep -v "$MARK\$" "$1" >"$tmp" || true
  cat "$tmp" >"$1"
  rm -f "$tmp"
}

main() {
  local link="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/tinify-claude" rc

  if [[ "${1:-}" == "--remove" ]]; then
    [[ -L "$link" ]] && rm "$link" && say "removed  $link"
    while IFS= read -r rc; do unhook "$rc"; done < <(rc_files)
    say "removed  the shell hook (takes effect in new terminals)"
    [[ -d "$DEST/.git" ]] && say "the files are still in $DEST — delete that folder to finish"
    return 0
  fi

  command -v jq >/dev/null 2>&1 ||
    die "jq is required — install it first (macOS: brew install jq · Debian/Ubuntu: sudo apt install jq)"

  # Where are the files? Next to this script when run from a checkout;
  # otherwise (piped from curl) clone or update them.
  local here="" src="${BASH_SOURCE[0]:-}"
  if [[ -n "$src" && -f "$(dirname "$src")/tinify-claude" ]]; then
    here=$(cd "$(dirname "$src")" && pwd)
  else
    command -v git >/dev/null 2>&1 || die "git is required to download tinify-claude"
    if [[ -d "$DEST/.git" ]]; then
      git -C "$DEST" pull --ff-only --quiet || die "could not update $DEST"
      say "updated  $DEST"
    elif [[ -e "$DEST" ]]; then
      die "$DEST already exists and is not a tinify-claude checkout — move it, or set TINIFY_CLAUDE_HOME"
    else
      git clone --depth 1 --quiet "$REPO" "$DEST" || die "could not clone $REPO"
      say "cloned   $DEST"
    fi
    here="$DEST"
  fi
  chmod +x "$here/tinify-claude"

  if [[ -e "$link" && ! -L "$link" ]]; then
    die "$link exists and is not a link — move it out of the way and run this again"
  fi
  mkdir -p "$(dirname "$link")"
  ln -sfn "$here" "$link"
  say "linked   $link → $here"

  # written with $HOME where possible, so the line survives a renamed home folder
  local shown="$here"
  [[ "$here" == "$HOME"/* ]] && shown="\$HOME/${here#"$HOME"/}"
  while IFS= read -r rc; do
    unhook "$rc"
    printf '[ -f "%s/shell.sh" ] && . "%s/shell.sh"  %s\n' "$shown" "$shown" "$MARK" >>"$rc"
    say "hooked   $rc"
  done < <(rc_files)

  command -v python3 >/dev/null 2>&1 || say "note     python3 not found: you'll get the numbers as plain text instead of the animation"
  command -v claude >/dev/null 2>&1 || say "note     claude not found on your PATH yet — install Claude Code to use this"
  say ""
  say "Done. Open a new terminal, start claude, and type /tinify-claude"
}

# wrapped in a function and called last, so a download cut short runs nothing
main "$@"
