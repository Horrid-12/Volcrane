#!/usr/bin/env python3
"""Turn the agent's concluding message into SlipCode's result file.

The agent already ends a run with its own summary of what it did, so no
second model call is made. This script cleans that text, redacts obvious
credentials, derives a developer-style commit message from it (a subject
summarizing the changes, then the conclusion as the body without the
duplicated opening line), and attaches per-file line counts from
``git diff --numstat -z`` (plus A/M/D letters from
``git diff --name-status -z``).
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SECRET = re.compile(
    r"(?:"
    r"gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|(?i:(?:api[_-]?key|token|secret|password|passwd)\s*[:=]\s*)\S{8,}"
    r"|(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{43}=(?![A-Za-z0-9+/=])"
    r")",
    re.S,
)

SUBJECT_LIMIT = 72
BODY_LIMIT = 12000
DEFAULT_SUBJECT = "Apply changes"
DEFAULT_BODY = "Automated changes."
# The brand stays out of commit messages. File names such as
# "slipcode_seal.py" and branch names such as "slipcode/work" are
# identifiers, not prose, and are left alone.
BRAND = re.compile(r"(?i)\bslipcode\b(['’]s)?(?![-\w/]|\.\w)")
PATH = re.compile(r"(?:[A-Za-z]:)?(?:[\\/][\w.-]+){2,}[\\/]?")


def _clean(text: str) -> str:
    text = ANSI.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
    text = CONTROL.sub("", text)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip()


def _redact(text: str) -> str:
    return SECRET.sub("[redacted]", text)


def _scrub_brand(text: str) -> str:
    # A clause whose only point is the brand (often a negation about who
    # made the change) is dropped whole rather than rewritten, keeping the
    # sentence punctuation it carried.
    def drop_clause(match: re.Match[str]) -> str:
        dropped = match.group(0)
        if dropped.startswith(","):
            return "." if dropped.rstrip().endswith((".", "!", "?")) else ""
        if dropped[:1] in (".", "!", "?"):
            return ". "
        return ""

    text = re.sub(
        r"(?i)(?:^|[.!?]\s+|,\s*)(?:not|never|isn't|isn’t|wasn't|wasn’t)\s+(?:made\s+by\s+|by\s+)?slipcode\b(?![-\w/]|\.\w)(?:[^.!?\n]*[.!?])?",
        drop_clause,
        text,
    )

    def repl(match: re.Match[str]) -> str:
        possessive = bool(match.group(1))
        at_sentence_start = match.start() == 0 or text[match.start() - 2 : match.start()] in (
            ". ",
            "\n",
        )
        word = "The agent" if at_sentence_start else "the agent"
        return word + ("'s" if possessive else "")

    return BRAND.sub(repl, text)


def _prepare(text: str) -> str:
    return _scrub_brand(_redact(_clean(text)))


def conclusion(raw: str) -> str:
    """The agent's message, cleaned and redacted, capped at BODY_LIMIT."""
    text = _prepare(raw)
    if len(text) > BODY_LIMIT:
        text = text[:BODY_LIMIT].rsplit("\n", 1)[0].rstrip()
    return text or DEFAULT_BODY


def _shorten_paths(text: str) -> str:
    """Keep only the last segment of absolute paths, so a runner path does
    not push the rest of a subject out of view."""

    def repl(match: re.Match[str]) -> str:
        base = re.split(r"[\\/]", match.group(0).rstrip("\\/"))[-1]
        return base or match.group(0)

    return PATH.sub(repl, text)


def _first_sentence(text: str) -> str:
    """The first sentence of the first non-empty line, markers stripped.

    A terminator only counts at whitespace or end of line, so dots inside
    file names and versions (``numbers.txt``, ``v1.2.3``) do not end it.
    """
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.search(r"[.!?](?=\s|$)", line)
        sentence = line[: match.end()] if match else line
        sentence = sentence.lstrip("-* ").strip()
        return sentence.rstrip(".!?").strip()
    return ""


def _subject_from_files(files: list[dict[str, object]]) -> str:
    """An imperative subject naming the changes, e.g. ``Add README.md`` or
    ``Update parser.ts, config.ts and 2 more files``."""
    if not files:
        return ""
    statuses = {str(record.get("status", "M")) for record in files}
    if statuses == {"A"}:
        verb = "Add"
    elif statuses == {"D"}:
        verb = "Remove"
    else:
        verb = "Update"
    names = [str(record["path"]).replace("\\", "/").rstrip("/").split("/")[-1] for record in files]
    if len(names) == 1:
        listing = names[0]
    elif len(names) == 2:
        listing = f"{names[0]} and {names[1]}"
    else:
        listing = f"{names[0]}, {names[1]} and {len(names) - 2} more files"
    candidate = f"{verb} {listing}"
    if len(candidate) > 90 and len(names) > 1:
        rest = len(names) - 1
        candidate = f"{verb} {names[0]} and {rest} more file{'s' if rest != 1 else ''}"
    if len(candidate) > 90:
        candidate = candidate[:90].rsplit(" ", 1)[0].rstrip(" .,:;-")
    return candidate or DEFAULT_SUBJECT


def subject(text: str, files: list[dict[str, object]] | None = None) -> str:
    """The commit subject: the conclusion's first sentence when it fits, or
    a summary composed from the changed files when it does not."""
    sentence = _first_sentence(_shorten_paths(text))
    sentence = " ".join(sentence.replace("`", " ").split()).strip()
    if SUBJECT_LIMIT >= len(sentence) >= 10:
        return sentence
    from_files = _subject_from_files(files or [])
    if from_files:
        return from_files
    if len(sentence) > SUBJECT_LIMIT:
        cut = sentence[:SUBJECT_LIMIT]
        if " " in cut:
            cut = cut.rsplit(" ", 1)[0]
        return cut.rstrip(" .,:;-") or DEFAULT_SUBJECT
    return DEFAULT_SUBJECT


def commit_body(text: str, subj: str) -> str:
    """The conclusion as a commit body: paths shortened, leading headings
    dropped, and the opening sentence dropped when it is the subject."""
    body = _shorten_paths(text)
    lines = body.splitlines()
    lines = [line for line in lines]
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith("#")):
        lines.pop(0)
    body = "\n".join(lines).strip()
    first_raw = _first_sentence(body)
    first = " ".join(first_raw.replace("`", " ").split())
    if first and first == subj:
        start = body.find(first_raw)
        if start != -1:
            body = body[start + len(first_raw) :].lstrip(" .!?\n")
    return body.strip()


def read_numstat(path: str) -> list[dict[str, object]]:
    """Turn ``git diff --numstat -z --no-renames`` output into file records."""
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return []

    files: list[dict[str, object]] = []
    seen: set[str] = set()
    for record in raw.split(b"\0"):
        if not record:
            continue
        parts = record.split(b"\t", 2)
        if len(parts) != 3:
            continue
        additions_raw, deletions_raw, name = parts
        path_text = name.decode("utf-8", "replace").strip()
        if not path_text or path_text in seen:
            continue
        binary = additions_raw == b"-" or deletions_raw == b"-"
        try:
            additions = 0 if binary else int(additions_raw)
            deletions = 0 if binary else int(deletions_raw)
        except ValueError:
            continue
        seen.add(path_text)
        files.append(
            {
                "path": path_text,
                "additions": additions,
                "deletions": deletions,
                "binary": binary,
            }
        )
    files.sort(key=lambda item: str(item["path"]))
    return files


def read_name_status(path: str) -> dict[str, str]:
    """Turn ``git diff --name-status -z --no-renames`` output into path -> letter."""
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return {}

    # With -z git terminates both the status and the path with NUL; without
    # it, status and path share a line separated by a tab. Normalizing tabs
    # to NULs makes both shapes a flat sequence of (status, path) tokens.
    tokens = [token.strip() for token in raw.replace(b"\t", b"\0").split(b"\0")]
    tokens = [token for token in tokens if token]
    statuses: dict[str, str] = {}
    for index in range(0, len(tokens) - 1, 2):
        letter = tokens[index].decode("utf-8", "replace")[:1].upper()
        path_text = tokens[index + 1].decode("utf-8", "replace").strip()
        if letter and path_text:
            statuses[path_text] = letter
    return statuses


def build(
    raw: str,
    fallback_subject: str = DEFAULT_SUBJECT,
    numstat: str | None = None,
    name_status: str | None = None,
) -> dict[str, object]:
    body = conclusion(raw)
    cleaned = _prepare(raw)
    files: list[dict[str, object]] = []
    if numstat:
        files = read_numstat(numstat)
        if name_status:
            statuses = read_name_status(name_status)
            for record in files:
                letter = statuses.get(str(record["path"]))
                if letter:
                    record["status"] = letter
    subj = subject(cleaned, files) if cleaned else fallback_subject
    result: dict[str, object] = {
        "subject": subj,
        "body": body,
        "commitBody": commit_body(cleaned, subj) if cleaned else "",
    }
    if numstat:
        result["files"] = files
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--conclusion", required=True, help="the agent's final message")
    parser.add_argument("--out", required=True, help="message.json to write")
    parser.add_argument("--fallback-subject", default=DEFAULT_SUBJECT)
    parser.add_argument(
        "--numstat",
        help="git diff --numstat -z --no-renames output for per-file line counts",
    )
    parser.add_argument(
        "--name-status",
        help="git diff --name-status -z --no-renames output for per-file A/M/D letters",
    )
    args = parser.parse_args(argv)

    try:
        raw = Path(args.conclusion).read_text(encoding="utf-8", errors="replace")
    except OSError:
        raw = ""

    result = build(raw, args.fallback_subject, args.numstat, args.name_status)
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
