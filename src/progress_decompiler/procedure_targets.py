"""Conservative lexical screening of source oracles; never reconstruct from them."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import re
from pathlib import Path

from .binary_reader import BoundedBinary
from .corpus import index_corpus, load_pair_manifest, match_corpus
from .procedure_links import link_procedure_records_to_code_ranges
from .procedure_records import parse_proc_records
from .segments import parse_segments_from_bytes, verified_segment_ranges

_NAME = r"[A-Za-z_][A-Za-z0-9_-]*"
_START = re.compile(rf"(?im)^[\t ]*(PROCEDURE|FUNCTION)\s+({_NAME})\b([^:.]*?)(:|\.)")
_EVENT = re.compile(r"(?i)\b(END\s+(?:PROCEDURE|FUNCTION)\s*\.|END\s*\.|(?:DO|REPEAT|CASE|FOR\s+EACH)\b[^.\n:]*:)")
_WORDS = re.compile(_NAME)
_CONSTRUCTS = ("DEFINE VARIABLE", "DEFINE PARAMETER", "ASSIGN", "IF", "ELSE", "DO", "REPEAT", "CASE", "RETURN", "DISPLAY", "RUN", "MESSAGE", "FOR EACH", "FIND", "CAN-FIND", "BUFFER", "QUERY", "CREATE", "DELETE")
_ALLOWED = set("DEFINE VARIABLE VAR PARAMETER INPUT OUTPUT INPUT-OUTPUT AS NO-UNDO INITIAL EXTENT INTEGER INT64 DECIMAL CHARACTER CHAR LOGICAL DATE DATETIME DATETIME-TZ RAW LONGCHAR MEMPTR HANDLE WIDGET-HANDLE COM-HANDLE RECID ROWID TRUE FALSE YES NO UNKNOWN ASSIGN IF THEN ELSE DO END PROCEDURE FUNCTION REPEAT WHILE CASE WHEN OTHERWISE RETURN RETURNS AND OR NOT EQ NE LT LE GT GE MODULO FOR EACH FIRST LAST FIND CAN-FIND CREATE DELETE SUBSTRING TRIM LEFT-TRIM RIGHT-TRIM STRING INTEGER DECIMAL LENGTH REPLACE CAPS LC ENTRY NUM-ENTRIES LOOKUP INDEX R-INDEX ABS ROUND TRUNCATE MAXIMUM MINIMUM DATE TODAY NOW YEAR MONTH DAY VALID-OBJECT VALID-HANDLE NO-ERROR ERROR-STATUS ERROR GET-MESSAGE NUM-MESSAGES CURRENT-VALUE NEXT-VALUE".split())
_DECL = re.compile(rf"(?i)\bDEFINE\s+(?:(?:INPUT|OUTPUT|INPUT-OUTPUT)\s+PARAMETER|(?:VARIABLE|VAR))\s+({_NAME})\b")
_TEMP = re.compile(rf"(?i)\bDEFINE\s+(?:NEW\s+)?(?:GLOBAL\s+)?TEMP-TABLE\s+({_NAME})\b")
_DB = re.compile(rf"(?i)\b(FOR\s+EACH|FOR\s+FIRST|FOR\s+LAST|FIND|CAN-FIND|CREATE|DELETE)\s*\(?\s*(?:FIRST\s+|LAST\s+|NEXT\s+|PREV\s+|EACH\s+)?({_NAME})")


def mask_source(text: str) -> tuple[str, bool]:
    """Preserve offsets and newlines, masking nested comments and quoted literals."""
    out = list(text)
    i = 0
    depth = 0
    quote = None
    while i < len(text):
        if depth:
            if text.startswith("/*", i):
                out[i:i + 2] = "  "; depth += 1; i += 2; continue
            if text.startswith("*/", i):
                out[i:i + 2] = "  "; depth -= 1; i += 2; continue
            if text[i] not in "\r\n": out[i] = " "
        elif quote:
            ch = text[i]
            if ch not in "\r\n": out[i] = " "
            if ch == "~" and i + 1 < len(text):
                i += 1
                if text[i] not in "\r\n": out[i] = " "
            elif ch == quote:
                if i + 1 < len(text) and text[i + 1] == quote:
                    i += 1; out[i] = " "
                else:
                    quote = None
        elif text.startswith("/*", i):
            out[i:i + 2] = "  "; depth = 1; i += 2; continue
        elif text[i] in "\"'":
            quote = text[i]; out[i] = " "
        i += 1
    return "".join(out), bool(depth or quote)


def extract_blocks(text: str) -> list[dict[str, object]]:
    clean, incomplete = mask_source(text)
    temps = {m.group(1).upper() for m in _TEMP.finditer(clean)}
    spans: list[tuple[int, int]] = []
    blocks: list[dict[str, object]] = []
    cursor = 0
    while match := _START.search(clean, cursor):
        kind, name, tail, terminator = match.groups()
        cursor = match.end()
        if re.search(r"(?i)\b(FORWARD|IN\s+SUPER)\b", tail) or terminator == ".":
            continue
        depth = 0
        end = None
        for event in _EVENT.finditer(clean, cursor):
            value = event.group().upper()
            if value.startswith("END"):
                if re.match(r"END\s+(PROCEDURE|FUNCTION)", value) or depth == 0:
                    end = event.end(); break
                depth -= 1
            else:
                depth += 1
        found_end = end is not None
        if not found_end:
            end = len(clean)
        body = clean[match.end():end]
        params = {m.group(1).upper() for m in re.finditer(rf"(?i)\b(?:INPUT|OUTPUT|INPUT-OUTPUT)\s+({_NAME})\s+AS\s+{_NAME}", tail)}
        block = _classify(body, temps | params, incomplete or not found_end)
        block.update(kind=kind.lower(), name=name, source_offset=match.start(), source_end=end)
        blocks.append(block); spans.append((match.start(), end)); cursor = end
    main = list(clean)
    for start, end in spans:
        for index in range(start, end):
            if main[index] not in "\r\n": main[index] = " "
    main_block = _classify("".join(main), temps, incomplete)
    main_block.update(kind="main", name="<main>", source_offset=0, source_end=len(text))
    return [main_block, *blocks]


def _classify(body: str, temps: set[str], incomplete: bool) -> dict[str, object]:
    dependencies: set[str] = set()
    if incomplete: dependencies.add("incomplete_lexical_block")
    if re.search(r"[{}]", body): dependencies.add("include_or_preprocessor_unresolved")
    for label, pattern in {
        "shared": r"\bSHARED\b", "external_run": r"\bRUN\b", "ui": r"\b(?:FRAME|WIDGET|WINDOW|BROWSE|BUTTON|FILL-IN|DIALOG-BOX|DISPLAY|VIEW|ENABLE|DISABLE|UPDATE|PROMPT-FOR|MESSAGE|ALERT-BOX)\b",
        "buffer_or_query_unresolved": r"\b(?:BUFFER|QUERY|OPEN\s+QUERY)\b",
        "preprocessor": r"(?m)^\s*&", "dynamic_or_qualified_reference": r"::|\b[A-Za-z_][\w-]*:[A-Za-z_]|\b(?:DYNAMIC-FUNCTION|DYNAMIC-INVOKE|THIS-PROCEDURE)\b",
    }.items():
        if re.search(pattern, body, re.I): dependencies.add(label)
    for match in _DB.finditer(body):
        if match.group(2).upper() not in temps:
            dependencies.add("database_or_unknown:" + match.group(2))
    # A fail-closed allowlist rejects unrecognised names, including globals and
    # unverified functions. This can reject safe blocks; it cannot prove safety.
    local = {m.group(1).upper() for m in _DECL.finditer(body)} | temps
    database_words = {m.group(1).upper() for m in _DB.finditer(body)}
    for word in _WORDS.findall(body):
        upper = word.upper()
        if upper not in _ALLOWED and upper not in local and upper not in database_words:
            dependencies.add("unresolved_identifier:" + word)
    constructs = [word for word in _CONSTRUCTS if re.search(r"(?i)\b" + r"\s+".join(word.split()) + r"\b", body)]
    return {"statements": body.count("."), "constructs": constructs, "dependencies": sorted(dependencies)}


def screen_corpus(root: Path) -> dict[str, object]:
    files = index_corpus(root)
    matching = match_corpus(files, manifest_pairs=load_pair_manifest(root, files)["pairs"])
    results = []
    for pair in matching["pairs"]:
        source_path = root / pair["source"]
        source_bytes = source_path.read_bytes()
        blocks = extract_blocks(source_bytes.decode("latin-1"))
        data = BoundedBinary.read(root / pair["r_code"]).data
        records = parse_proc_records(data)
        try:
            segments = parse_segments_from_bytes(data)
            ranges = verified_segment_ranges(segments) if segments.fixed_table is not None else ()
            links = link_procedure_records_to_code_ranges(records, data, ranges)
        except ValueError:
            links = ()
        for block in blocks:
            matching_links = [link for link in links if link.procedure_name.casefold() == block["name"].casefold()]
            matching_records = [record for record in records if record.name.casefold() == block["name"].casefold()]
            if len(matching_links) == 1:
                link = matching_links[0].as_dict()
                status = link["status"] if link["status"] in {"candidate", "ambiguous"} else "unresolved"
            elif len(matching_links) > 1:
                status, link = "ambiguous", None
            else:
                status, link = "unresolved", None
            block.update(r_code=pair["r_code"], source_oracle=pair["source"], source_sha256=sha256(source_bytes).hexdigest(), mapping={"status": status, "link": link, "records": [asdict(record) for record in matching_records]})
            results.append(block)
    order = {"candidate": 0, "ambiguous": 1, "unresolved": 2}
    ranking = sorted(results, key=lambda b: (bool(b["dependencies"]), order[b["mapping"]["status"]], b["statements"], len(b["constructs"]), b["r_code"], b["name"]))
    free = [block for block in ranking if not block["dependencies"]]
    return {"claim": "Source oracles are used only for screening, never as reconstruction input. Lexical screening is conservative, not proof of independence or code boundaries.", "pair_count": len(matching["pairs"]), "ambiguous_pairs": matching["ambiguous"], "totals": {"blocks": len(results), "free": len(free), "free_mapping": dict(Counter(b["mapping"]["status"] for b in free))}, "top5_constructs": sorted({c for b in free[:5] for c in b["constructs"]}), "blocks": results, "ranking": ranking}
