#!/usr/bin/env python3
"""Normalize an AI-written result for SlipCode.

The model is asked for a JSON object with a one-line subject, a Markdown body,
and three short reviewer sections (what changed, what was not done, what to
check). Models sometimes wrap JSON in prose or code fences, so this script finds
the first usable object, removes terminal control codes, redacts obvious
credentials, and falls back to a generic result when parsing fails. It can also
attach per-file line counts from ``git diff --numstat -z``.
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
BODY_LIMIT = 4000
SECTION_LIMIT = 2000
DEFAULT_SUBJECT = "Apply SlipCode changes"
DEFAULT_BODY = "Automated changes from SlipCode."
DEFAULT_DONE = "See the commit description and the files changed below."
DEFAULT_NOT_DONE = "Nothing obvious from the diff."
DEFAULT_NEXT = "Review the diff, run the checks you rely on, and merge when ready."


def _clean(text: str) -> str:
    text = ANSI.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
    text = CONTROL.sub("", text)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip()


def _redact(text: str) -> str:
    return SECRET.sub("[redacted]", text)


def _subject(text: str) -> str:
    text = " ".join(_clean(text).split())
    text = text.strip("`'\"*# ").strip()
    text = re.sub(r"^slipcode\s*[:\-]\s*", "", text, flags=re.I)
    if re.fullmatch(r"(?:run|sealed transcript)\s+\d+", text, flags=re.I):
        text = ""
    if len(text) > SUBJECT_LIMIT:
        text = text[:SUBJECT_LIMIT]
        if " " in text:
            text = text.rsplit(" ", 1)[0]
        text = text.rstrip(" .,:;-")
    return text or DEFAULT_SUBJECT


def _body(text: str) -> str:
    text = _clean(text)
    if len(text) > BODY_LIMIT:
        text = text[:BODY_LIMIT].rsplit("\n", 1)[0].rstrip()
    return text or DEFAULT_BODY


def _section(text: str, fallback: str) -> str:
    text = _clean(text)
    if len(text) > SECTION_LIMIT:
        text = text[:SECTION_LIMIT].rsplit("\n", 1)[0].rstrip()
    return text or fallback


def _find(raw: str) -> dict[str, object] | None:
    raw = ANSI.sub("", raw)
    decoder = json.JSONDecoder()
    for index, char in enumerate(raw):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(raw[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and isinstance(value.get("subject"), str):
            if value["subject"].strip():
                return value
    return None


def normalize(
    raw: str,
    fallback_subject: str = DEFAULT_SUBJECT,
    fallback_body: str = DEFAULT_BODY,
) -> dict[str, str]:
    data = _find(raw)
    subject = data.get("subject") if data else ""
    body = data.get("body") if data else ""
    done = data.get("done") if data else ""
    not_done = data.get("notDone") if data else ""
    next_step = data.get("next") if data else ""
    cleaned_body = _body(_redact(body) if isinstance(body, str) else fallback_body)
    return {
        "subject": _subject(
            _redact(subject) if isinstance(subject, str) else fallback_subject
        ),
        "body": cleaned_body,
        "done": _section(
            _redact(done) if isinstance(done, str) else "",
            cleaned_body if cleaned_body != DEFAULT_BODY else DEFAULT_DONE,
        ),
        "notDone": _section(
            _redact(not_done) if isinstance(not_done, str) else "",
            DEFAULT_NOT_DONE,
        ),
        "next": _section(
            _redact(next_step) if isinstance(next_step, str) else "",
            DEFAULT_NEXT,
        ),
    }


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in", dest="input", required=True, help="raw model output")
    parser.add_argument("--out", dest="output", required=True, help="message.json to write")
    parser.add_argument("--fallback-subject", default=DEFAULT_SUBJECT)
    parser.add_argument("--fallback-body", default=DEFAULT_BODY)
    parser.add_argument(
        "--numstat",
        help="git diff --numstat -z --no-renames output for per-file line counts",
    )
    args = parser.parse_args(argv)

    try:
        raw = Path(args.input).read_text(encoding="utf-8", errors="replace")
    except OSError:
        raw = ""

    result: dict[str, object] = normalize(
        raw, args.fallback_subject, args.fallback_body
    )
    if args.numstat:
        result["files"] = read_numstat(args.numstat)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
