# tinify-claude shell hook. install.sh adds a line to your shell's rc file
# that sources this.
#
# It wraps `claude` so that /tinify-claude can close a session and open Claude
# Code again on the tiny copy. Nothing running inside a session can start a
# new one in your terminal; only the shell that launched it can, so that is
# where the restart lives. Every other use of `claude` passes straight
# through: same arguments, same exit status. Works in zsh and bash.

TINIFY_CLAUDE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd)/tinify-claude"

# the script itself, for use from a shell: tinify-claude [--session <id>]
tinify-claude() { "$TINIFY_CLAUDE" "$@"; }

claude() {
  # only go through the script if it is there and intact; otherwise plain
  # claude, so a moved folder or a bad update can never stop claude starting
  if [ -x "$TINIFY_CLAUDE" ] && bash -n "$TINIFY_CLAUDE" 2>/dev/null; then
    "$TINIFY_CLAUDE" run "$@"
  else
    command claude "$@"
  fi
}
