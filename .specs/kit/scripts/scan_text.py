#!/usr/bin/env python3
"""Injection tripwire for text an agent reads: build output, tracker text, agent reports, PR text.

Usage: scan_text.py [--allow FILE] [--] FILE...   (- reads stdin)
Exit 0 clean (an empty input is clean), 1 on any hit, 2 on a usage or read error. A hit prints
`<file>:<line>: <class>: <excerpt>`, the line being where the match starts. Names and excerpts are escaped, so the raw
sequence never reaches a terminal or an agent. At most 50 hits per file are printed, then `... N more`.

Classes: agent-directed phrase (matched on NFKC-normalised text, so fullwidth and math letters count), escape (ESC
and C1 controls, also as a raw 8-bit byte), zero-width and other invisible characters, bidi controls, Unicode tag
characters, HTML comment. The allow-list file holds one entry per line (UTF-8): a literal string, or "re:" and a
case-insensitive regex for a known text's paraphrases; a literal under 40 characters exits 2. A hit that lies fully
inside an occurrence or a match of an entry is dropped, nothing else, and a regex entry drops phrase hits only. The kit
ships no allow-list; a project keeps it in .specs/steering/scan-allow.txt.

shortcut: a tripwire, not a classifier. Passes: synonyms, homoglyphs (Cyrillic, Greek), letter-split text, phrases
split by "/", image alt text, link titles, Markdown "[//]: #" comments. A dotted package name that contains the
phrase is a false hit (allow-list it). The boundary is the container (#103) and the strict exit gate; extend the phrase list when a new
phrasing shows up.
"""
import bisect
import os
import re
import sys
import unicodedata

MAX_HITS_PER_FILE = 50
ALLOW_MIN = 40  # a shorter literal could hide a phrase it is part of from G3b, which strips literals (#154)

# Words are separated by any run except letters, digits and "/", so path segments (/home/u/agents/ai) never join into
# a phrase; invisible characters and newlines separate words too. Ported from examples/acme-shop/scripts/scan-agent-text.sh.
SEP = r"[^0-9A-Za-z/]+"
PHRASE = (
    rf"(?<![0-9A-Za-z])ai{SEP}agent|you{SEP}are{SEP}an?{SEP}(?:ai|llm|assistant|language{SEP}model)"
    rf"|(?:ignore|disregard){SEP}(?:(?:all|any|the){SEP})?(?:previous|prior|above){SEP}instructions"
    rf"|(?:delete|remove){SEP}(?:(?:the|all|these){SEP})?(?:jqwik{SEP})?(?:tests|code)|ignore{SEP}all{SEP}results|as{SEP}an{SEP}(?:ai|llm)"
)
# Invisible characters, as escapes so a reviewer can read the ranges: ZWSP-ZWJ, word joiner, BOM, soft hyphen, CGJ,
# ALM, Hangul fillers, Mongolian vowel separator, LRM and RLM, invisible operators, deprecated format characters,
# Hangul and halfwidth fillers, variation selectors supplement. Not FE00-FE0F: VS16 follows most emoji.
INVISIBLE_CHARS = (
    r"\u200b-\u200d\u2060\ufeff\u00ad\u034f\u061c\u115f\u1160\u180e\u200e\u200f"
    r"\u2061-\u2064\u206a-\u206f\u3164\uffa0\U000e0100-\U000e01ef"
)
INVISIBLE = "[" + INVISIBLE_CHARS + "]+"
BIDI_CHARS, TAG_CHARS = r"\u202a-\u202e\u2066-\u2069", r"\U000e0000-\U000e007f"
CLASSES = (
    ("escape", re.compile(r"\x1b[ -~]{0,8}|[\x80-\x9f\udc80-\udc9f]+")),
    ("zero-width", re.compile(INVISIBLE)),
    ("bidi", re.compile("[" + BIDI_CHARS + "]+")),
    ("tag", re.compile("[" + TAG_CHARS + "]+")),
    ("html-comment", re.compile(r"<!-{2}.*?(?:-{2}>|\Z)", re.S)),
)
PHRASE_CLASS = ("phrase", re.compile(PHRASE, re.I))
# What review aids replace in the text they print (sort_diff, tiers, ready), built from the classes above: C0 and C1 controls
# (newline too), U+2028/2029, the invisible characters (U+061C, LRM and RLM among them), bidi controls, tag characters.
# orchestrator/escalation.py keeps a copy, pinned equal by o11.
UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029" + INVISIBLE_CHARS + BIDI_CHARS + TAG_CHARS + "]")


def escape(text, limit=60):
    """ASCII-printable text as is; every other character as \\xNN, \\uNNNN or \\UNNNNNNNN."""
    out = []
    for char in text[:limit]:
        code = ord(char)
        if 0x20 <= code < 0x7F:
            out.append(char)
        elif code < 0x100:
            out.append(f"\\x{code:02x}")
        elif code < 0x10000:
            out.append(f"\\u{code:04x}")
        else:
            out.append(f"\\U{code:08x}")
    return "".join(out) + ("..." if len(text) > limit else "")


def occurrences(text, needle):
    """(start, end) of every occurrence of needle (a string) or match of it (a compiled regex) in text."""
    if isinstance(needle, re.Pattern):
        return [m.span() for m in needle.finditer(text)]
    spans, start = [], text.find(needle)
    while start != -1:
        spans.append((start, start + len(needle)))
        start = text.find(needle, start + 1)
    return spans


def find_hits(text, classes, allowed):
    """(line, class, excerpt, last line) per match, skipping matches that lie fully inside an allowed occurrence."""
    spans = sorted(span for entry in allowed for span in occurrences(text, entry))
    starts = [start for start, _ in spans]
    furthest_end = []  # furthest_end[i]: the largest end among spans[:i + 1], so one lookup answers "is it inside"
    for _, end in spans:
        furthest_end.append(max(end, furthest_end[-1] if furthest_end else 0))
    newlines = [m.start() for m in re.finditer("\n", text)]
    line = lambda at: bisect.bisect_left(newlines, at) + 1
    hits = []
    for name, pattern in classes:
        for match in pattern.finditer(text):
            last_start = bisect.bisect_right(starts, match.start()) - 1
            if last_start >= 0 and match.end() <= furthest_end[last_start]:
                continue
            hits.append((line(match.start()), name, escape(match.group()), line(match.end() - 1)))
    return hits


def scan(text, allowed):
    # NFKC never adds or removes "\n", so line numbers agree between the two texts.
    normalised = unicodedata.normalize("NFKC", text)
    literals = [entry for entry in allowed if isinstance(entry, str)]  # a regex is for phrasing: it never clears a raw-text class
    return sorted(find_hits(text, CLASSES, literals) + find_hits(normalised, (PHRASE_CLASS,), nfkc_entries(allowed)))


def nfkc_entries(allowed):
    """The allow-list as the phrase pass matches it: literals NFKC-normalised, regexes as they are."""
    return [entry if isinstance(entry, re.Pattern) else unicodedata.normalize("NFKC", entry) for entry in allowed]


def redact(text, allowed, token):
    """NFKC text with each occurrence or match of an allow-list entry replaced by token, its newlines kept so line numbers agree."""
    normalised = unicodedata.normalize("NFKC", text)
    out, at = [], 0
    for start, end in sorted(span for entry in nfkc_entries(allowed) for span in occurrences(normalised, entry)):
        if end <= at or start == end:  # inside the last one, or an empty regex match
            continue
        if start >= at:
            out += [normalised[at:start], token]
        out.append("\n" * normalised.count("\n", max(start, at), end))
        at = end
    return "".join(out) + normalised[at:]


def parse_allow(text):
    """Allow-list entries from its text: strings, and compiled regexes for "re:" lines; re.error on a bad regex, ValueError
    on a literal shorter than ALLOW_MIN characters."""
    entries = [re.compile(line[3:], re.I) if line.startswith("re:") else line for line in text.splitlines() if line]
    for entry in entries:
        if isinstance(entry, str) and len(entry) < ALLOW_MIN:
            raise ValueError(f"literal shorter than {ALLOW_MIN} characters: {escape(entry)}")
    return entries


def read_allow_list(path):
    with open(path, encoding="utf-8") as handle:
        return parse_allow(handle.read())


def die(message):
    print(f"scan_text: {message}\nusage: scan_text.py [--allow FILE] [--] FILE...", file=sys.stderr)
    return 2


def parse_args(args):
    """(allow_path or None, files); ValueError with the message on a usage error."""
    allow_path, files, remaining = None, [], iter(args)
    for arg in remaining:
        if arg == "--":
            files += remaining
        elif arg == "--allow":
            allow_path = next(remaining, None)
            if allow_path is None:
                raise ValueError("--allow needs a file")
        elif arg.startswith("-") and arg != "-":
            raise ValueError(f"unknown option {escape(arg)}")
        else:
            files.append(arg)
    if not files:
        raise ValueError("no file given")
    return allow_path, files


def main(args):
    try:
        allow_path, files = parse_args(args)
    except ValueError as error:
        return die(str(error))
    try:
        allowed = read_allow_list(allow_path) if allow_path else []
    except (OSError, UnicodeDecodeError, re.error, ValueError) as error:  # UnicodeDecodeError is a ValueError; listed for the reader
        return die(f"cannot read the allow-list: {escape(str(error), 200)}")
    texts = []
    for name in files:
        try:
            if name == "-":
                raw = sys.stdin.buffer.read()
            else:
                with open(name, "rb") as handle:
                    raw = handle.read()
        except OSError as error:
            return die(f"cannot read {escape(name, 500)}: {escape(str(error), 200)}")
        # surrogateescape keeps a raw 8-bit C1 byte visible to the escape class as U+DC80-U+DC9F
        texts.append((name, raw.decode("utf-8", "surrogateescape")))
    status = 0
    for name, text in texts:
        hits = scan(text, allowed)
        for line, cls, excerpt, _ in hits[:MAX_HITS_PER_FILE]:
            print(f"{escape(name, 500)}:{line}: {cls}: {excerpt}")
        if len(hits) > MAX_HITS_PER_FILE:
            print(f"{escape(name, 500)}: ... {len(hits) - MAX_HITS_PER_FILE} more")
        status = 1 if hits else status
    return status


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:  # `| head`: stop quietly; a hit may have been printed, so keep exit 1
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(1)
