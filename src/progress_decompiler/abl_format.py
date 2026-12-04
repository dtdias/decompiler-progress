"""Classic ABL indentation for recovered code. Whitespace-only and fail-closed.

Applied only when assembling the `.p` (reconstruction.py). The frozen decoder and
its renderer are never changed, so gates that compile the render are unaffected.

Rules (4 spaces per level): DO:/REPEAT:/FOR ...:/PROCEDURE ...:/FUNCTION ...: open
a block closed by END. / END PROCEDURE. / END FUNCTION.; CASE x: holds WHEN/OTHERWISE
lines one level deeper, closed by END CASE.; `IF ... THEN`, `ELSE IF ... THEN` and `ELSE` (without DO:)
indent exactly one following statement; `IF ... THEN` / `ELSE` / `WHEN ... THEN` /
`OTHERWISE` followed by `DO:` are joined onto one line. Keyword case is never changed.

Anything unexpected (unbalanced quotes, comments, unmatched closers, unclosed blocks)
raises AblFormatError; the caller then keeps the original text and records a warning.
"""

from __future__ import annotations

import re

INDENT = "    "
_CLOSER = re.compile(r"END(?: (CASE|PROCEDURE|FUNCTION))?\.")


class AblFormatError(ValueError):
    """Recovered code outside the formatter's grammar; the original text must be kept."""


def _scan_line(line: str) -> tuple[str, list[str]]:
    """Return (code with string contents blanked, string literals) for one line.

    Strings may not span lines; comments are refused because the renderer never emits them.
    """
    masked: list[str] = []
    literals: list[str] = []
    quote: str | None = None
    current: list[str] = []
    index = 0
    while index < len(line):
        character = line[index]
        if quote is None:
            if line.startswith("/*", index) or line.startswith("//", index):
                raise AblFormatError("comment inside recovered code")
            if character in ('"', "'"):
                quote = character
                current = [character]
                masked.append(character)
            else:
                masked.append(character)
            index += 1
            continue
        if character == quote:
            if index + 1 < len(line) and line[index + 1] == quote:
                current.extend((quote, quote))
                masked.append("  ")
                index += 2
                continue
            current.append(quote)
            literals.append("".join(current))
            masked.append(quote)
            quote = None
            index += 1
            continue
        current.append(character)
        masked.append(" ")
        index += 1
    if quote is not None:
        raise AblFormatError("string literal spans lines")
    return "".join(masked), literals


def abl_signature(source: str) -> tuple[str, tuple[str, ...]]:
    """Non-whitespace characters outside string literals, plus the literals in order.

    Two texts with equal signatures differ only by whitespace outside string literals.
    """
    code_parts: list[str] = []
    literals: list[str] = []
    for line in source.replace("\r\n", "\n").split("\n"):
        masked, found = _scan_line(line)
        literals.extend(found)
        # String contents are blanked in `masked`, so dropping whitespace leaves only code tokens.
        code_parts.append("".join(character for character in masked if not character.isspace()))
    return "".join(code_parts), tuple(literals)


def _is_closer(code: str) -> str | None:
    match = _CLOSER.fullmatch(code)
    if match is None:
        return None
    return "case" if match.group(1) == "CASE" else "block"


def format_abl(source: str) -> str:
    """Return `source` re-indented in classic ABL style; raise AblFormatError if not provably whitespace-only."""
    raw_lines = source.replace("\r\n", "\n").split("\n")
    entries: list[tuple[str, str]] = []
    for raw in raw_lines:
        text = raw.strip()
        if not text:
            entries.append(("", ""))
            continue
        masked, _ = _scan_line(text)
        entries.append((text, masked.strip().upper()))

    merged: list[tuple[str, str]] = []
    index = 0
    while index < len(entries):
        text, code = entries[index]
        follows_do = index + 1 < len(entries) and entries[index + 1][1] == "DO:"
        if text and follows_do and (code.endswith(" THEN") or code in ("ELSE", "OTHERWISE")):
            merged.append((f"{text} {entries[index + 1][0]}", f"{code} DO:"))
            index += 2
            continue
        merged.append((text, code))
        index += 1

    stack: list[str] = []
    output: list[str] = []
    for text, code in merged:
        if not text:
            output.append("")
            continue
        closer = _is_closer(code)
        if closer is not None:
            if not stack or stack[-1] != closer:
                raise AblFormatError(f"unmatched closer {text!r}")
            stack.pop()
            output.append(INDENT * len(stack) + text)
            while stack and stack[-1] in ("if", "when"):
                stack.pop()
            continue
        if code.startswith("WHEN ") or code.startswith("OTHERWISE"):
            if not stack or stack[-1] != "case":
                raise AblFormatError(f"WHEN outside CASE: {text!r}")
            output.append(INDENT * len(stack) + text)
            if code.endswith(":"):
                stack.append("block")
            elif code.endswith(" THEN") or code == "OTHERWISE":
                stack.append("when")
            else:
                raise AblFormatError(f"unsupported WHEN/OTHERWISE form: {text!r}")
            continue
        if code.endswith(":"):
            output.append(INDENT * len(stack) + text)
            stack.append("case" if code.startswith("CASE ") else "block")
            continue
        if code == "ELSE" or ((code.startswith("IF ") or code.startswith("ELSE IF ")) and code.endswith(" THEN")):
            output.append(INDENT * len(stack) + text)
            stack.append("if")
            continue
        output.append(INDENT * len(stack) + text)
        while stack and stack[-1] in ("if", "when"):
            stack.pop()
    if stack:
        raise AblFormatError(f"unclosed blocks at end: {stack!r}")
    formatted = "\n".join(output)
    if abl_signature(formatted) != abl_signature(source):
        raise AblFormatError("formatter changed non-whitespace content")
    return formatted
