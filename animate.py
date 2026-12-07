#!/usr/bin/env python3
"""The terminal view of a tinify-claude run.

The session's context is drawn as a grid of cells. The tool work dissolves out
of it, one kind at a time, and what is kept closes up into a small block — the
tiny copy — with the freed room left visible as faint dots. It plays in the
terminal itself, in place, and leaves its last frame behind in the scrollback.

Every frame is a pure function of time (Show.frame(t)), so skipping ahead, the
static view and the last frame of the animation are all the same code.
Python 3.8+, standard library only, 256 colours (Terminal.app has no truecolor).
"""
import argparse
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import time

FPS = 30
COLS, ROWS = 36, 7

ESC = "\x1b["
RESET = ESC + "0m"
BOLD = ESC + "1m"
DIM = ESC + "38;5;244m"
KEPT = ESC + "38;5;33m"      # the conversation
FLOOR = ESC + "38;5;67m"     # what every session loads
TOOL = ESC + "38;5;245m"     # tool work, at rest
FLASH = ESC + "1;39m"        # a cell the moment it is stripped
EMPTY = ESC + "38;5;240m"    # room that was freed
GOOD = ESC + "1;38;5;35m"

# key in the cell sequence, key in the stats, singular, plural
KINDS = [
    ("r", "tool_results", "tool result", "tool results"),
    ("c", "tool_calls", "tool call", "tool calls"),
    ("t", "thinking", "thinking", "thinking"),
    ("i", "images", "image", "images"),
]

T_IN, T_HOLD, T_PHASE, T_PACK, T_FIN = 0.45, 0.35, 0.45, 0.55, 0.35


def tok(n):
    if n < 1000:
        return str(int(n))
    if n < 10000:
        return "%.1fk" % (n / 1000.0)
    return "%.0fk" % (n / 1000.0)


def size(b):
    if b >= 1048576:
        return "%.1fMB" % (b / 1048576.0)
    if b >= 1024:
        return "%.0fKB" % (b / 1024.0)
    return "%dB" % b


def count(n, one, many):
    return "{:,} {}".format(n, one if n == 1 else many)


def clamp(u):
    return 0.0 if u < 0 else 1.0 if u > 1 else u


def ease(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def share_out(weights, total):
    """Split `total` whole units across keys in proportion to their weights
    (largest remainder), giving every non-zero weight at least one if it fits."""
    keys = [k for k in weights if weights[k] > 0]
    out = {k: 0 for k in weights}
    if not keys or total <= 0:
        return out
    floor_each = 1 if total >= len(keys) else 0
    spare = total - floor_each * len(keys)
    whole = float(sum(weights[k] for k in keys))
    exact = dict((k, spare * weights[k] / whole) for k in keys)
    for k in keys:
        out[k] = floor_each + int(exact[k])
    left = total - sum(out.values())
    for k in sorted(keys, key=lambda k: exact[k] - int(exact[k]), reverse=True)[:left]:
        out[k] += 1
    return out


def paint(segs, width):
    """(style, text) pairs → one line, cut to `width` visible characters."""
    out, used = [], 0
    for style, text in segs:
        room = width - used
        if room <= 0:
            break
        if len(text) > room:
            text = text[: max(0, room - 1)] + "…"
        used += len(text)
        out.append(style + text + RESET if style else text)
    return "".join(out)


class Show:
    def __init__(self, d, width):
        self.d = d
        self.opening = d.get("next") == "open"   # Claude Code restarts on the copy next
        t = d["tokens"]
        self.before, self.after = t["before"], t["after"]
        self.floor, self.prose = min(t["floor"], t["before"]), t["prose"]
        self.saved = self.before > 0 and (self.before - self.after) / float(self.before) >= 0.05
        self.cols = max(14, min(COLS, (width - 4) // 2))
        self.inner = self.cols * 2
        self.n = self.cols * ROWS
        self.phases = [k for k in KINDS if d["stripped"][k[1]]["count"] > 0]
        self.t_strip = T_IN + T_HOLD
        self.t_pack = self.t_strip + T_PHASE * len(self.phases)
        self.t_fin = self.t_pack + T_PACK
        self.t_end = self.t_fin + T_FIN
        if self.saved:
            self._lay_out_cells()
        self.height = len(self.frame(self.t_end))

    # ---- the cells ---------------------------------------------------------

    def _lay_out_cells(self):
        d, n = self.d, self.n
        nf = max(1, int(round(n * self.floor / float(self.before)))) if self.floor else 0
        nk = max(1, int(round(n * self.prose / float(self.before))))
        ns = max(0, n - nf - nk)
        quota = share_out(dict((k[0], d["stripped"][k[1]]["bytes"]) for k in self.phases), ns)
        quota["k"] = nk

        # Walk the real conversation so the cells sit where their content sat:
        # a kind emits a cell each time it has got through another 1/quota of
        # its own total.
        seq = [s for s in d.get("seq", []) if quota.get(s[0], 0) > 0 and s[1] > 0]
        totals = {}
        for kind, w in seq:
            totals[kind] = totals.get(kind, 0) + w
        done = {k: 0 for k in quota}
        prog = {k: 0.0 for k in quota}
        order = []
        for kind, w in seq:
            prog[kind] += w / float(totals[kind])
            while done[kind] < quota[kind] and (done[kind] + 0.5) / quota[kind] <= prog[kind] + 1e-9:
                order.append(kind)
                done[kind] += 1
        for kind in quota:  # a kind the walk never met: spread it evenly
            rest = quota[kind] - done[kind]
            for j in range(rest):
                order.insert(int((j + 0.5) / rest * len(order)), kind)

        kinds = (["f"] * nf + order + ["f"] * n)[:n]
        phase_of = dict((k[0], i) for i, k in enumerate(self.phases))
        seen, packed = {}, 0
        self.cells = []
        for idx, kind in enumerate(kinds):
            j = seen.get(kind, 0)
            seen[kind] = j + 1
            cell = {"kind": kind, "idx": idx, "j": j}
            if kind in ("k", "f"):
                cell["packed"] = packed
                packed += 1
            else:
                cell["phase"] = phase_of[kind]
            self.cells.append(cell)
        for cell in self.cells:
            cell["m"] = seen[cell["kind"]]
        self.survivors = packed

        # the token drop, handed out per kind in proportion to its cells
        drop = self.before - self.after
        self.share = {}
        for k in self.phases:
            self.share[k[0]] = drop * quota[k[0]] / float(ns) if ns else drop / float(len(self.phases))

    def _cell(self, cell, t):
        """Where a cell is at time t and how it looks, or None once it's gone."""
        age = t - T_IN * cell["idx"] / float(self.n)
        if age < 0:
            return None
        kind = cell["kind"]
        style = KEPT if kind == "k" else FLOOR if kind == "f" else TOOL
        glyph = "·" if age < 0.04 else "▪" if age < 0.08 else "■"
        if kind in ("k", "f"):
            pos = cell["idx"] + (cell["packed"] - cell["idx"]) * ease((t - self.t_pack) / T_PACK)
            return int(round(pos)), style, glyph
        gone = t - (self.t_strip + cell["phase"] * T_PHASE + cell["j"] / float(cell["m"]) * T_PHASE * 0.5)
        if gone < 0:
            return cell["idx"], style, glyph
        if gone < 0.09:
            return cell["idx"], FLASH, "■"
        if gone < 0.16:
            return cell["idx"], TOOL, "▪"
        if gone < 0.23:
            return cell["idx"], TOOL, "·"
        return None

    def _grid(self, t):
        slots = [None] * self.n  # type: list
        for i in range(self.n):
            if t >= T_IN * i / float(self.n):
                slots[i] = (EMPTY, "·")
        for cell in self.cells:
            v = self._cell(cell, t)
            if v:
                slots[v[0]] = (v[1], v[2])
        rows = []
        for r in range(ROWS):
            segs = []
            for style, glyph in (s or ("", " ") for s in slots[r * self.cols:(r + 1) * self.cols]):
                segs.append((style, glyph + " "))
            rows.append(segs)
        return rows

    # ---- the words ---------------------------------------------------------

    def _title(self):
        name = "tinify-claude"
        title = self.d.get("title") or ""
        room = self.inner - len(name) - 3
        if len(title) > room:
            title = title[: max(0, room - 1)] + "…"
        return [(BOLD, name), ("", " " * (self.inner - len(name) - len(title))), (DIM, title)]

    def _counter(self, t):
        if t >= self.t_fin:
            pct = int(round((self.before - self.after) * 100.0 / self.before))
            left = [("", tok(self.before) + " → "), (BOLD, "~" + tok(self.after) + " tokens"),
                    ("", "   "), (GOOD, "−%d%%" % pct)]
            disk = "%s → %s on disk" % (size(self.d["disk"]["before"]), size(self.d["disk"]["after"]))
            used = sum(len(s[1]) for s in left)
            return left + [("", " " * max(2, self.inner - used - len(disk))), (DIM, disk)]
        now = self.before
        for i, k in enumerate(self.phases):
            now -= self.share[k[0]] * ease((t - self.t_strip - i * T_PHASE) / T_PHASE)
        return [(BOLD, tok(now) + " tokens"), (DIM, "  in this session's context")]

    def _kept(self):
        m = self.d["messages"]
        return [(KEPT, "■ "), ("", "kept      "),
                ("", "%s · %s, word for word" % (count(m["prompts"], "prompt", "prompts"),
                                                  count(m["replies"], "reply", "replies")))]

    def _stripped(self, t):
        segs = [(TOOL, "■ " if t < self.t_pack else "· "), ("", "stripped  ")]
        shown = 0
        for i, k in enumerate(self.phases):
            u = (t - self.t_strip - i * T_PHASE) / T_PHASE
            if u <= 0:
                break
            n = self.d["stripped"][k[1]]["count"]
            if shown:
                segs.append((DIM, " · "))
            if u < 1:
                segs.append((BOLD, count(int(round(n * ease(u))), k[2], k[3])))
            else:
                segs.append(("", count(n, k[2], k[3])))
            shown += 1
        if not shown:
            segs.append((DIM, "tool work, thinking and images"))
        return segs

    def _next(self):
        if self.opening:
            return [(BOLD, "→ "), ("", "opening the tiny copy"), (DIM, "   r  full report in the browser")]
        return [(BOLD, "→ "), ("", "claude --resume %s" % self.d["new"])]

    def frame(self, t):
        """Every line of the view at time t."""
        if not self.saved:
            d = self.d
            lines = [[], self._title(), [],
                     [("", "This session is still small, so its context barely changes.")],
                     [], self._kept(),
                     [(TOOL, "· "), ("", "on disk   %s → %s" % (size(d["disk"]["before"]), size(d["disk"]["after"])))],
                     [], self._next()]
        else:
            done = t >= self.t_fin
            lines = [[], self._title(), [], self._counter(t), []]
            lines += self._grid(t)
            lines += [[], self._kept(),
                      [(FLOOR, "■ "), ("", "loaded    "),
                       (DIM, "system prompt, tools, CLAUDE.md: in every session")],
                      self._stripped(t), [],
                      self._next() if done else []]
        return ["  " + paint(segs, self.inner) for segs in lines]


class Keys:
    """Single keypresses from the terminal, without waiting for enter."""

    def __init__(self):
        self.fd, self.saved = None, None
        if sys.stdin.isatty():
            import termios
            import tty
            self.fd = sys.stdin.fileno()
            self.saved = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)

    def wait(self, seconds):
        """Sleep up to `seconds`; return a key if one was pressed."""
        if self.fd is None:
            time.sleep(max(0, seconds))
            return ""
        ready, _, _ = select.select([self.fd], [], [], max(0, seconds))
        return os.read(self.fd, 32).decode("utf-8", "ignore") if ready else ""

    def restore(self):
        if self.saved is not None and self.fd is not None:
            import termios
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)


def main():
    ap = argparse.ArgumentParser(description="tinify-claude's terminal view")
    ap.add_argument("--data", required=True, help="the run's stats, as JSON")
    ap.add_argument("--report", default="", help="path of the full HTML report")
    ap.add_argument("--static", action="store_true", help="no motion: draw the final view once")
    ap.add_argument("--hold", type=float, default=0.0, help="seconds to stay on the final view (a key ends it)")
    args = ap.parse_args()

    with open(args.data) as f:
        data = json.load(f)
    term = shutil.get_terminal_size((80, 24))
    show = Show(data, term.columns)
    out = sys.stdout
    tty = out.isatty()
    still = args.static or not tty or not show.saved or term.lines <= show.height

    def last_words():
        if args.report and not show.opening:
            out.write("  " + DIM + "report  " + RESET + args.report + "\n")

    if not tty:
        out.write("\n".join(show.frame(show.t_end)) + "\n")
        last_words()
        return

    keys = Keys()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        out.write(ESC + "?25l")
        first, skip, start = True, still, time.monotonic()
        while True:
            t = show.t_end if skip else min(show.t_end, time.monotonic() - start)
            # one write per frame, wrapped in a synchronised update, so no tearing
            head = "" if first else "\r" + ESC + "%dA" % (show.height - 1)
            out.write(ESC + "?2026h" + head + "\n".join(l + ESC + "K" for l in show.frame(t)) + ESC + "?2026l")
            out.flush()
            first = False
            if t >= show.t_end:
                break
            if keys.wait(1.0 / FPS):  # any key skips to the end
                skip = True
        out.write("\n")
        last_words()
        out.flush()
        if args.hold > 0:
            key = keys.wait(args.hold)
            if key in ("r", "R") and args.report:
                opener = "open" if shutil.which("open") else "xdg-open"
                subprocess.call([opener, args.report], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except KeyboardInterrupt:
        out.write("\n")
    finally:
        out.write(ESC + "?25h" + RESET)
        out.flush()
        keys.restore()


if __name__ == "__main__":
    main()
