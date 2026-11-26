"""Isolated, opt-in behavioural comparison of decoded functions against source oracles.

Derived from gate.py SHA-256 5117d7c7a2cac3dbb77cc4ef5881f3572920da9980d1eabe866216d1fd344a8a.
Only generated drivers and harnesses are executed; input R-code is never executed.
The harness executes copied oracle function bodies. Treat those bodies as executable
code and run this gate only on explicitly authorized, reviewed source oracles.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from itertools import product
from math import prod
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from . import function_decoder, openedge
from .encoding import write_bytes_atomically
from .samples import assert_safe_output_directory

VECTORS = {
    "INTEGER": ("0", "1", "-1", "7", "255", "-30", "2147483647", "?", "2", "3", "4", "5", "6"),
    "CHARACTER": ('""', '"x"', '"  abc  "', '"?"', '" a b "', '"N/A"', "?", '"' + 'a' * 40 + '"', '"' + 'b c' * 40 + '"', '"' + 'z' * 260 + '"'),
    "LOGICAL": ("TRUE", "FALSE", "?"),
    "DECIMAL": ("0.0", "1.5", "-2.75", "1000.125", "?"),
    "DATE": ("1/1/2024", "2/29/2024", "12/31/1999", "?"),
    # v11 limit: no handle values are generated (no valid handle source in the harness); only unknown.
    "HANDLE": ("?",),
    "COM-HANDLE": ("?",),
}
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_-]*\Z")


def parameter_vectors(types: list[str]) -> list[tuple[str, ...]]:
    axes = [VECTORS[t.upper()] for t in types]
    count = prod(len(axis) for axis in axes)
    if count <= 96: return list(product(*axes))
    result = []
    for k in range(96):
        index = (k * count) // 96
        values = []
        for axis in reversed(axes):
            index, digit = divmod(index, len(axis))
            values.append(axis[digit])
        result.append(tuple(reversed(values)))
    return result


# Preprocessor (&-prefixed) lines. Only lines whose first token is & are directives;
# AppBuilder section markers are metadata and may sit inside or around a routine. Any other
# directive is either a conditional (&IF/&ELSE/&ENDIF) or a define; neither is decidable here.
_DIRECTIVE_LINE = re.compile(r"(?im)^([ \t]*)&([A-Za-z][A-Za-z0-9_-]*)[^\n]*")
_INLINE_DIRECTIVE = re.compile(r"(?i)(?<![{\w])&(?:IF|THEN|ELSE|ELSEIF|ENDIF|SCOPED-DEFINE|GLOBAL-DEFINE|UNDEFINE)(?![\w-])")
_SECTION_DIRECTIVES = frozenset({"ANALYZE-SUSPEND", "ANALYZE-RESUME"})


def _directives(mask: str) -> list[tuple[int, int, str]]:
    """(start, end, KEYWORD) for each line-start &directive in a code mask."""
    return [(m.start(), m.end(), m.group(2).upper()) for m in _DIRECTIVE_LINE.finditer(mask)]


def _blank_directives(mask: str, directives: list[tuple[int, int, str]]) -> str:
    """Replace directive lines with spaces, keeping every offset and newline."""
    pieces, position = [], 0
    for start, end, _ in directives:
        pieces.append(mask[position:start])
        pieces.append(" " * (end - start))
        position = end
    pieces.append(mask[position:])
    return "".join(pieces)


def _conditional_depth(directives: list[tuple[int, int, str]], position: int) -> int | None:
    """Open &IF count before position; None when an &ENDIF or &ELSE has no matching &IF (unbalanced)."""
    depth = 0
    for start, _, keyword in directives:
        if start >= position:
            break
        if keyword == "IF":
            depth += 1
        elif keyword in ("ELSE", "ELSEIF") and depth == 0:
            return None
        elif keyword == "ENDIF":
            depth -= 1
            if depth < 0:
                return None
    return depth


def _has_refused_directive(directives: list[tuple[int, int, str]], start: int, end: int) -> bool:
    return any(keyword not in _SECTION_DIRECTIVES for position, _, keyword in directives if start <= position < end)


def extract_oracle_function(source: str, name: str) -> str | None:
    return oracle_extraction(source, name, "FUNCTION")[0]


def extract_oracle_procedure(source: str, name: str) -> str | None:
    return oracle_extraction(source, name, "PROCEDURE")[0]


def oracle_extraction(source: str, name: str, kind: str) -> tuple[str | None, str]:
    """Return (definition, "ok") or (None, refusal reason). Never chooses a preprocessor branch."""
    if not IDENTIFIER.fullmatch(name):
        return None, "invalid-name"
    raw_mask = _code_mask(source)
    directives = _directives(raw_mask)
    # Inline (non-line-start) conditionals or defines cannot be located safely: refuse the file.
    if _INLINE_DIRECTIVE.search(_blank_directives(raw_mask, directives)):
        return None, "inline-preprocessor-directive"
    if kind == "FUNCTION":
        pattern = rf"\bFUNCTION\s+{re.escape(name)}\s+RETURNS(?:(?!FORWARD)[^.])*?:.*?END\s+FUNCTION\s*\."
        matches = list(re.finditer(pattern, source, re.I | re.S))
        if not matches:
            return None, "no-definition"
        if len(matches) > 1:
            return None, "ambiguous-definitions"
        start, end = matches[0].span()
        depth_before = _conditional_depth(directives, start)
        if depth_before != 0:
            return None, "unbalanced-conditional" if depth_before is None else "definition-inside-conditional"
        if _has_refused_directive(directives, start, end):
            return None, "preprocessor-conditional-in-body"
        return matches[0].group(0), "ok"

    mask = _blank_directives(raw_mask, directives)
    terminators = re.compile(r"([.:])(?=\s|$)")
    header = re.compile(r"(?i)PROCEDURE\s+([A-Za-z][A-Za-z0-9_-]*)(?:\s+PRIVATE)?")
    declarations: list[tuple[int, int, str]] = []
    command_start = 0
    for terminator in terminators.finditer(mask):
        text = mask[command_start:terminator.start()]
        leading = len(text) - len(text.lstrip())
        command = text.strip()
        header_match = header.fullmatch(command)
        if header_match:
            header_start = command_start + leading
            line_start = mask.rfind("\n", 0, header_start) + 1
            if not mask[line_start:header_start].strip(" \t"):
                declarations.append((header_start, terminator.end(), header_match.group(1)))
        command_start = terminator.end()

    block_word = re.compile(r"(?i)(?<![\w:.-])(?:DO|REPEAT|FOR|CASE)(?![\w-])")
    routine_command = re.compile(r"(?i)^(?:PROCEDURE|FUNCTION)(?![\w-])")
    end_command = re.compile(r"(?i)^END(?![\w-])(?:\s+(PROCEDURE|CASE)(?![\w-]))?\s*$")
    matches: list[str] = []
    for start, body_start, procedure_name in declarations:
        if procedure_name.casefold() != name.casefold():
            continue
        # A header under an open or unbalanced &IF may not exist in every build.
        depth_before = _conditional_depth(directives, start)
        if depth_before != 0:
            return None, "unbalanced-conditional" if depth_before is None else "definition-inside-conditional"
        depth = 1
        command_start = body_start
        end = None
        reason = "unterminated-body"
        for terminator in terminators.finditer(mask, body_start):
            command = mask[command_start:terminator.start()].strip()
            marker = terminator.group(1)
            if routine_command.match(command):
                return None, "nested-routine-header"
            if marker == ":":
                if not command:
                    return None, "ambiguous-terminator"
                if re.fullmatch(r"[\w-]+", command) and not block_word.search(command):
                    command_start = terminator.end()
                    continue
                if block_word.search(command):
                    depth += 1
                else:
                    return None, "ambiguous-terminator"
            else:
                ending = end_command.fullmatch(command)
                if ending:
                    depth -= 1
                    if depth < 0:
                        return None, "unbalanced-end"
                    if depth == 0:
                        if ending.group(1) and ending.group(1).casefold() == "case":
                            return None, "unbalanced-end"
                        end = terminator.end()
                        break
            command_start = terminator.end()
        if end is None:
            return None, reason
        # Conditionals or defines inside the body would make the copied text depend on the preprocessor.
        if _has_refused_directive(directives, start, end):
            return None, "preprocessor-conditional-in-body"
        matches.append(source[start:end])
    if not matches:
        return None, "no-definition"
    if len(matches) > 1:
        return None, "ambiguous-definitions"
    return matches[0], "ok"


def _code_mask(source: str) -> str:
    """Keep offsets while hiding ABL strings and comments from name matching."""
    mask = list(source)
    i = 0
    while i < len(source):
        start = i
        if source.startswith("/*", i):
            i += 2
            depth = 1
            while i < len(source) and depth:
                if source.startswith("/*", i): depth += 1; i += 2
                elif source.startswith("*/", i): depth -= 1; i += 2
                else: i += 1
        elif source.startswith("//", i):
            i = source.find("\n", i)
            if i < 0: i = len(source)
        elif source[i] in "\"'":
            quote = source[i]
            i += 1
            while i < len(source):
                if source[i] == "~" and i + 1 < len(source): i += 2
                elif source[i] == quote:
                    if i + 1 < len(source) and source[i + 1] == quote: i += 2
                    else: i += 1; break
                else: i += 1
        else:
            i += 1
            continue
        mask[start:i] = " " * (i - start)
    return "".join(mask)


def _name_pattern(names: list[str]) -> str:
    if any(not IDENTIFIER.fullmatch(name) for name in names):
        raise ValueError("invalid function name")
    return "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))


def _known_calls(source: str, names: list[str]) -> set[str]:
    if not names: return set()
    pattern = rf"(?<![A-Za-z0-9_-])({_name_pattern(names)})(?![A-Za-z0-9_-])\s*\("
    return {m.group(1).casefold() for m in re.finditer(pattern, _code_mask(source), re.I)}


def rename_function_calls(source: str, names: list[str], prefix: str) -> str:
    if not names: return source
    alternatives = _name_pattern(names)
    pattern = rf"(?<![A-Za-z0-9_-])({alternatives})(?![A-Za-z0-9_-])(?=\s*\()|\bFUNCTION\s+({alternatives})(?![A-Za-z0-9_-])"
    edits = []
    for match in re.finditer(pattern, _code_mask(source), re.I):
        group = 1 if match.group(1) is not None else 2
        start, end = match.span(group)
        edits.append((start, end))
    for start, end in reversed(edits):
        source = source[:start] + prefix + source[start:end] + source[end:]
    return source


def rename_program_symbols(source: str, names: list[str], prefix: str) -> str:
    """Rename function calls, FUNCTION/PROCEDURE declarations, and RUN targets."""
    if not names: return source
    alternatives = _name_pattern(names)
    token = re.compile(rf"(?<![A-Za-z0-9_-])({alternatives})(?![A-Za-z0-9_-])", re.I)
    mask = _code_mask(source)
    edits = []
    for match in token.finditer(mask):
        before = mask[:match.start()].rstrip()
        after = mask[match.end():]
        if re.search(r"\b(?:RUN|FUNCTION|PROCEDURE)$", before, re.I) or re.match(r"\s*\(", after):
            edits.append(match.span(1))
    for start, end in reversed(edits): source = source[:start] + prefix + source[start:end] + source[end:]
    return source


def adapt_oracle_procedure(source: str, name: str, parameters: list[dict]) -> tuple[str, list[str]]:
    """Replace PARAMETER LIKE with decoder-signature AS types; other field attrs remain unverified."""
    types = {str(p["name"]).casefold(): function_decoder.TYPES.get(p["type"])
             for p in parameters if function_decoder.TYPES.get(p["type"])}
    adapted = []
    pattern = re.compile(r"(\bDEF(?:INE)?\s+(?:INPUT|OUTPUT|INPUT-OUTPUT)\s+PARAM(?:ETER)?\s+)([\w-]+)\s+LIKE\s+[\w-]+(?:\.[\w-]+)?", re.I)
    def replace(match):
        param_name = match.group(2)
        type_name = types.get(param_name.casefold())
        if type_name is None: return match.group(0)
        adapted.append(f"{name}.{param_name}")
        return f"{match.group(1)}{param_name} AS {type_name}"
    return pattern.sub(replace, source), adapted


def _forward_declarations(sources: list[str], names: list[str], prefix: str) -> list[str]:
    """Build prototypes so mutually-referencing definitions compile in either order."""
    declarations = []
    for source in sources:
        masked = _code_mask(source)
        for match in re.finditer(r"\bFUNCTION\s+([A-Za-z][A-Za-z0-9_-]*)\s+RETURNS\b.*?:", masked, re.I | re.S):
            name = match.group(1)
            if name.casefold() not in {item.casefold() for item in names}:
                continue
            header = source[match.start():match.end() - 1].strip()
            header = rename_function_calls(header, [name], prefix)
            declarations.append(header + " FORWARD.")
    return list(dict.fromkeys(declarations))


def build_harness(name: str, reconstructed: str, oracle: str, parameter_types: list[str], *,
                  reconstructed_functions: list[str] | None = None,
                  oracle_functions: list[str] | None = None,
                  oracle_source: str | None = None) -> tuple[str, list[tuple[str, ...]]]:
    if not IDENTIFIER.fullmatch(name):
        raise ValueError("invalid function name")
    vectors = parameter_vectors(parameter_types)
    rec_sources = reconstructed_functions if reconstructed_functions is not None else [reconstructed]
    ora_sources = oracle_functions if oracle_functions is not None else [oracle]
    def names_for(sources):
        names = []
        for source in sources:
            match = re.search(r"\bFUNCTION\s+([A-Za-z][A-Za-z0-9_-]*)\s+RETURNS\b", _code_mask(source), re.I)
            if match is None: raise ValueError("function declaration missing")
            names.append(match.group(1))
        return names
    rec_names, ora_names = names_for(rec_sources), names_for(ora_sources)
    if name.casefold() not in {n.casefold() for n in rec_names} or name.casefold() not in {n.casefold() for n in ora_names}:
        raise ValueError("function declaration missing")
    rec = "\n\n".join(rename_function_calls(src, rec_names, "Rec_") for src in rec_sources)
    ora = "\n\n".join(rename_function_calls(src, ora_names, "Ora_") for src in ora_sources)
    rec_forwards = _forward_declarations(rec_sources, rec_names, "Rec_")
    raw_oracle = oracle_source if oracle_source is not None else oracle
    masked = _code_mask(raw_oracle)
    pattern = r"\bFUNCTION\s+([\w-]+)\s+RETURNS[^.:]*?FORWARD\s*\."
    ora_forwards = [rename_function_calls(raw_oracle[m.start():m.end()], ora_names, "Ora_")
                    for m in re.finditer(pattern, masked, re.I | re.S)
                    if m.group(1).casefold() in {n.casefold() for n in ora_names}]
    lines = ["DEFINE VARIABLE iT AS INT64 NO-UNDO.",
             "DEFINE VARIABLE vR AS CHARACTER CASE-SENSITIVE NO-UNDO.",
             "DEFINE VARIABLE vO AS CHARACTER CASE-SENSITIVE NO-UNDO.",
             "DEFINE VARIABLE rawR AS CHARACTER CASE-SENSITIVE NO-UNDO.",
             "DEFINE VARIABLE rawO AS CHARACTER CASE-SENSITIVE NO-UNDO.",
               "DEFINE STREAM sRes.", *rec_forwards, *ora_forwards, rec, ora,
             'OUTPUT STREAM sRes TO VALUE(ENTRY(1, SESSION:PARAMETER, "|")).',
             'OUTPUT TO VALUE(ENTRY(2, SESSION:PARAMETER, "|")).']
    for i, args in enumerate(vectors):
        joined = ", ".join(args)
        lines += [f'PUT UNFORMATTED "CALL|{name}|{i}|REC" SKIP.', 'vR = "TIMEOUT".', "iT = ETIME.",
                  "DO STOP-AFTER 3 ON STOP UNDO, LEAVE:", "  DO ON ERROR UNDO, THROW:",
                  f'  rawR = STRING(Rec_{name}({joined})).',
                  '  vR = (IF rawR = ? THEN "U" ELSE "V" + STRING(LENGTH(rawR)) + ":" + rawR).',
                  '  CATCH eR AS Progress.Lang.Error: vR = "ERR:" + STRING(eR:GetMessageNum(1)). END CATCH.',
                  "  END.", "END.", 'IF ETIME - iT >= 2500 THEN vR = "TIMEOUT".',
                  f'PUT UNFORMATTED "CALL|{name}|{i}|ORA" SKIP.', 'vO = "TIMEOUT".', "iT = ETIME.",
                  "DO STOP-AFTER 3 ON STOP UNDO, LEAVE:", "  DO ON ERROR UNDO, THROW:",
                  f'  rawO = STRING(Ora_{name}({joined})).',
                  '  vO = (IF rawO = ? THEN "U" ELSE "V" + STRING(LENGTH(rawO)) + ":" + rawO).',
                  '  CATCH eO AS Progress.Lang.Error: vO = "ERR:" + STRING(eO:GetMessageNum(1)). END CATCH.',
                  "  END.", "END.", 'IF ETIME - iT >= 2500 THEN vO = "TIMEOUT".',
                  f'PUT STREAM sRes UNFORMATTED "@@{name}|{i}|" STRING(LENGTH(vR)) "|" vR "|" STRING(LENGTH(vO)) "|" vO "~n".']
    lines += ['PUT STREAM sRes UNFORMATTED "END-OF-HARNESS" SKIP.', "OUTPUT STREAM sRes CLOSE.", "OUTPUT CLOSE.", "QUIT."]
    return "\n".join(lines) + "\n", vectors


def _unit_name(source: str) -> tuple[str, str]:
    match = re.search(r"\b(FUNCTION|PROCEDURE)\s+([A-Za-z][A-Za-z0-9_-]*)\b", _code_mask(source), re.I)
    if match is None: raise ValueError("function/procedure declaration missing")
    return match.group(2), match.group(1).upper()


def _framed_value_expression(expression: str) -> str:
    """Encode unknown as U; known scalar as V<len>:value after STRING conversion."""
    value = f"STRING({expression})"
    return f'(IF {expression} = ? THEN "U" ELSE "V" + STRING(LENGTH({value})) + ":" + {value})'


def _unit_behaviour(calls: list[dict]) -> str:
    """Match FUNCTION gate policy: equal diagnostics alone never approve SAME."""
    if any(call["status"] == "DIFF" for call in calls):
        return "diff"
    if any(call["status"] == "SAME" and not call["messages_rec"] and not call["messages_ora"] for call in calls):
        return "same"
    return "no-same"


def build_program_harness(name: str, kind: str, reconstructed_sources: list[str], oracle_sources: list[str],
                          parameters: list[dict] | list[str], *, oracle_source: str) -> tuple[str, list[tuple[str, ...]]]:
    """Build behavior harness for one decoded FUNCTION or internal PROCEDURE."""
    names_rec = [_unit_name(source)[0] for source in reconstructed_sources]
    names_ora = [_unit_name(source)[0] for source in oracle_sources]
    rec = "\n\n".join(rename_program_symbols(s, names_rec, "Rec_") for s in reconstructed_sources)
    ora = "\n\n".join(rename_program_symbols(s, names_ora, "Ora_") for s in oracle_sources)
    rec_functions = [s for s in reconstructed_sources if _unit_name(s)[1] == "FUNCTION"]
    ora_functions = [s for s in oracle_sources if _unit_name(s)[1] == "FUNCTION"]
    rec_names = [_unit_name(s)[0] for s in rec_functions]
    ora_names = [_unit_name(s)[0] for s in ora_functions]
    rec_forwards = _forward_declarations(rec_functions, rec_names, "Rec_") if rec_functions else []
    oracle_mask = _code_mask(oracle_source)
    ora_forwards = [rename_program_symbols(oracle_source[m.start():m.end()], ora_names, "Ora_")
                    for m in re.finditer(r"\bFUNCTION\s+[\w-]+\s+RETURNS[^.:]*?FORWARD\s*\.", oracle_mask, re.I | re.S)
                    if re.search(r"\bFUNCTION\s+([\w-]+)", m.group(0), re.I).group(1).casefold() in {n.casefold() for n in ora_names}]
    lines = ["DEFINE VARIABLE iT AS INT64 NO-UNDO.",
             "DEFINE VARIABLE vR AS CHARACTER CASE-SENSITIVE NO-UNDO.",
             "DEFINE VARIABLE vO AS CHARACTER CASE-SENSITIVE NO-UNDO.",
             "DEFINE VARIABLE rawR AS CHARACTER CASE-SENSITIVE NO-UNDO.",
             "DEFINE VARIABLE rawO AS CHARACTER CASE-SENSITIVE NO-UNDO.",
             "DEFINE STREAM sRes.", *rec_forwards, *ora_forwards, rec, ora,
             'OUTPUT STREAM sRes TO VALUE(ENTRY(1, SESSION:PARAMETER, "|")).',
             'OUTPUT TO VALUE(ENTRY(2, SESSION:PARAMETER, "|")).']
    if kind == "FUNCTION":
        types = [str(value).upper() for value in parameters]
        vectors = parameter_vectors(types)
        for index, args in enumerate(vectors):
            joined = ", ".join(args)
            for side, prefix, var in (("REC", "Rec_", "vR"), ("ORA", "Ora_", "vO")):
                raw = "rawR" if side == "REC" else "rawO"
                lines.extend([f'PUT UNFORMATTED "CALL|{name}|{index}|{side}" SKIP.', f'{var} = "TIMEOUT".',
                              "iT = ETIME.", "DO STOP-AFTER 3 ON STOP UNDO, LEAVE:",
                              "  DO ON ERROR UNDO, THROW:",
                              f'    {raw} = STRING({prefix}{name}({joined})).',
                              f'    {var} = (IF {raw} = ? THEN "U" ELSE "V" + STRING(LENGTH({raw})) + ":" + {raw}).',
                              f'    CATCH e AS Progress.Lang.Error: {var} = "ERR:" + STRING(e:GetMessageNum(1)). END CATCH.',
                              "  END.", "END.", f'IF ETIME - iT >= 2500 THEN {var} = "TIMEOUT".'])
            lines.append(f'PUT STREAM sRes UNFORMATTED "@@{name}|{index}|" STRING(LENGTH(vR)) "|" vR "|" STRING(LENGTH(vO)) "|" vO "~n".')
    elif kind == "PROCEDURE":
        params = parameters
        input_params = [p for p in params if p["mode"] in (1, 3)]
        vectors = parameter_vectors([function_decoder.TYPES[p["type"]] for p in input_params]) if input_params else [()]
        pvars = [f"pv_{i}" for i in range(len(params))]
        for j, p in enumerate(params): lines.insert(0, f"DEFINE VARIABLE {pvars[j]} AS {function_decoder.TYPES[p['type']]} NO-UNDO.")
        for index, args in enumerate(vectors):
            for side, prefix, var in (("REC", "Rec_", "vR"), ("ORA", "Ora_", "vO")):
                arg_iter = iter(args); setup, actual, output_values = [], [], []
                for j, p in enumerate(params):
                    if p["mode"] == 1: actual.append(f"INPUT {next(arg_iter)}")
                    elif p["mode"] == 3:
                        value = next(arg_iter); setup.append(f"{pvars[j]} = {value}.")
                        actual.append(f"INPUT-OUTPUT {pvars[j]}"); output_values.append(pvars[j])
                    else:
                        setup.append(f"{pvars[j]} = ?."); actual.append(f"OUTPUT {pvars[j]}"); output_values.append(pvars[j])
                frames = [_framed_value_expression("RETURN-VALUE")]
                frames.extend(_framed_value_expression(pvar) for pvar in output_values)
                collect = f'{var} = "RV=" + ' + " + ".join(frames) + "."
                run_args = " (" + ", ".join(actual) + ")" if actual else ""
                lines.extend([f'PUT UNFORMATTED "CALL|{name}|{index}|{side}" SKIP.', f'{var} = "TIMEOUT".',
                              "iT = ETIME.", "DO STOP-AFTER 3 ON STOP UNDO, LEAVE:",
                              "  DO ON ERROR UNDO, THROW:", *["    " + x for x in setup], "    RUN zz_reset_rv.",
                              f"    RUN {prefix}{name}{run_args}.", "    " + collect,
                              f'    CATCH e AS Progress.Lang.Error: {var} = "ERR:" + STRING(e:GetMessageNum(1)). END CATCH.',
                              "  END.", "END.", f'IF ETIME - iT >= 2500 THEN {var} = "TIMEOUT".'])
            lines.append(f'PUT STREAM sRes UNFORMATTED "@@{name}|{index}|" STRING(LENGTH(vR)) "|" vR "|" STRING(LENGTH(vO)) "|" vO "~n".')
        output_index = lines.index('OUTPUT STREAM sRes TO VALUE(ENTRY(1, SESSION:PARAMETER, "|")).')
        lines[output_index:output_index] = ['PROCEDURE zz_reset_rv:', '  RETURN "<none>".', 'END PROCEDURE.']
    else:
        raise ValueError(f"unsupported unit kind: {kind}")
    lines += ['PUT STREAM sRes UNFORMATTED "END-OF-HARNESS" SKIP.', "OUTPUT STREAM sRes CLOSE.", "OUTPUT CLOSE.", "QUIT."]
    return "\n".join(lines) + "\n", vectors


def _hash(data: bytes) -> str:
    return sha256(data).hexdigest()


def _select_oracle_path(path: Path, corpus_root: Path, oracle_filename: str | None = None) -> tuple[Path | None, list[Path]]:
    """Select only unique same-basename .p/.w source; never guess among candidates."""
    if oracle_filename is not None:
        selected = path.parent / oracle_filename
        return (selected, [selected]) if selected.is_file() else (None, [])
    try:
        relative = path.resolve().relative_to(corpus_root.resolve())
        candidates = [corpus_root / relative.with_suffix(ext) for ext in (".p", ".w")]
        candidates = [candidate for candidate in candidates if candidate.is_file()]
    except ValueError:
        candidates = [candidate for candidate in corpus_root.rglob("*")
                      if candidate.is_file() and candidate.stem.casefold() == path.stem.casefold()
                      and candidate.suffix.casefold() in (".p", ".w")]
    candidates = sorted(set(candidate.resolve() for candidate in candidates), key=lambda candidate: str(candidate).casefold())
    return (candidates[0], candidates) if len(candidates) == 1 else (None, candidates)


def _compiler_warnings(stdout: str, stderr: str) -> list[str]:
    return [line for line in (stdout + "\n" + stderr).splitlines()
            if "will not be reached" in line.casefold() or re.search(r"\b15090\b", line)]


def normalize_messages(lines: list[str]) -> list[str]:
    normalized = []
    for line in lines:
        line = re.sub(r"\b(?:Rec_|Ora_)(?=[A-Za-z])", "", line, flags=re.I)
        line = re.sub(r"\bLine\s+\d+\b", "Line", line, flags=re.I)
        line = re.sub(r"(?:[A-Za-z]:[\\/]|/)[^\s]*?harness\.p\b", "<harness>", line, flags=re.I)
        normalized.append(line)
    return normalized


def parse_messages(lines: list[str], function_name: str, count: int) -> dict[tuple[int, str], list[str]]:
    expected = [(i, side) for i in range(count) for side in ("REC", "ORA")]
    result = {}
    current = None
    next_index = 0
    for line in lines:
        if line.startswith("CALL|"):
            if next_index >= len(expected): raise ValueError(f"unexpected marker: {line}")
            index, side = expected[next_index]
            if line != f"CALL|{function_name}|{index}|{side}": raise ValueError(f"invalid marker: {line}")
            current = (index, side)
            result[current] = []
            next_index += 1
        elif current is None:
            raise ValueError(f"message before first marker: {line}")
        else:
            result[current].append(line)
    if next_index != len(expected): raise ValueError("missing message markers")
    return result


def classify_results(value_rec: str, value_ora: str,
                     messages_rec: list[str] | None = None,
                     messages_ora: list[str] | None = None) -> str:
    if normalize_messages(messages_rec or []) != normalize_messages(messages_ora or []): return "DIFF"
    rec_error, ora_error = value_rec.startswith("ERR:"), value_ora.startswith("ERR:")
    if value_rec == value_ora == "TIMEOUT": return "SAME-ERROR"
    if value_rec == value_ora and rec_error and ora_error and re.fullmatch(r"ERR:-?\d+", value_rec): return "SAME-ERROR"
    if value_rec == value_ora and not rec_error and not ora_error: return "SAME"
    return "DIFF"


def parse_harness_rows(rows: list[str], vectors: list[tuple[str, ...]],
                       messages: dict[tuple[int, str], list[str]], function_name: str | None = None) -> list[dict]:
    if len(rows) != len(vectors) + 1 or not rows or rows[-1] != "END-OF-HARNESS":
        raise ValueError("missing terminator, extra output or incomplete calls")
    calls = []
    for index, (row, args) in enumerate(zip(rows[:-1], vectors)):
        parts = row.split("\x01")
        if len(parts) != 4 or (function_name is not None and parts[0] != function_name) or parts[1] != str(index):
            raise ValueError(f"invalid harness output: {row}")
        rec, ora = parts[2:4]
        rec_messages, ora_messages = messages[(index, "REC")], messages[(index, "ORA")]
        status = classify_results(rec, ora, rec_messages, ora_messages)
        calls.append({"arguments": list(args), "status": status, "value_rec": rec, "value_ora": ora,
                      "messages_rec": rec_messages, "messages_ora": ora_messages,
                      "messages_equal": bool(rec_messages or ora_messages) and status != "DIFF"})
    return calls


def parse_harness_bytes(data: bytes, vectors: list[tuple[str, ...]],
                        messages: dict[tuple[int, str], list[str]], function_name: str | None = None) -> list[dict]:
    """Parse length-framed result fields without treating payload newlines as rows."""
    text = data.decode("cp850", errors="strict")
    pos, calls = 0, []
    for index in range(len(vectors)):
        def fail(reason):
            raise ValueError(f"{reason} at position {pos}")
        def until_delimiter(delimiter="|"):
            nonlocal pos
            end = text.find(delimiter, pos)
            if end < 0:
                fail("truncated harness output")
            value, pos = text[pos:end], end + len(delimiter)
            return value
        name = until_delimiter()
        call_index = until_delimiter()
        if not name.startswith("@@") or (function_name is not None and name != "@@" + function_name) or call_index != str(index):
            fail("invalid result identity")
        length_rec = until_delimiter()
        if not length_rec.isascii() or not length_rec.isdecimal(): fail("invalid result length")
        rec_length = int(length_rec)
        rec = text[pos:pos + rec_length]
        if len(rec) != rec_length:
            fail("truncated result value")
        pos += rec_length
        if not text.startswith("|", pos): fail("missing result field delimiter")
        pos += 1
        length_ora = until_delimiter()
        if not length_ora.isascii() or not length_ora.isdecimal(): fail("invalid result length")
        ora_length = int(length_ora)
        ora = text[pos:pos + ora_length]
        if len(ora) != ora_length:
            fail("truncated result value")
        pos += ora_length
        if text.startswith("\r\n", pos): pos += 2
        elif text.startswith("\n", pos): pos += 1
        else: fail("missing result row terminator")
        rec_messages, ora_messages = messages[(index, "REC")], messages[(index, "ORA")]
        status = classify_results(rec, ora, rec_messages, ora_messages)
        calls.append({"arguments": list(vectors[index]), "status": status, "value_rec": rec, "value_ora": ora,
                      "messages_rec": rec_messages, "messages_ora": ora_messages,
                      "messages_equal": bool(rec_messages or ora_messages) and status != "DIFF"})
    if text[pos:] != "END-OF-HARNESS\n" and text[pos:] != "END-OF-HARNESS\r\n" and text[pos:] != "END-OF-HARNESS":
        raise ValueError(f"missing harness terminator or extra output at position {pos}")
    return calls


def _p_bytes(source: str) -> bytes:
    return source.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n").encode("cp850", errors="strict")


def _parameter_types(abl: str) -> list[str]:
    match = re.search(r"\bRETURNS\s+\w+\s*\((.*?)\)\s*:", abl, re.I | re.S)
    if not match:
        raise ValueError("unsupported function signature")
    params = match.group(1).strip()
    if not params:
        return []
    result = []
    for param in params.split(","):
        match = re.fullmatch(r"\s*INPUT\s+([A-Za-z][A-Za-z0-9_-]*)\s+AS\s+(INTEGER|CHARACTER|LOGICAL|DECIMAL|DATE|HANDLE|COM-HANDLE)\s*", param, re.I)
        if not match:
            raise ValueError("unsupported parameter")
        result.append(match.group(2).upper())
    return result


def _dependency_sources(name: str, decoded: list[dict], oracle_source: str,
                        known_names: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Resolve reachable definitions without executing or consulting them for decoding."""
    by_name = {item["name"].casefold(): item for item in decoded}
    oracle_names = re.findall(r"\bFUNCTION\s+([A-Za-z][A-Za-z0-9_-]*)\s+RETURNS\b", _code_mask(oracle_source), re.I)
    names = list(dict.fromkeys([*known_names, *oracle_names]))
    seen, missing, oracles = set(), set(), {}

    def visit(current):
        key = current.casefold()
        if key in seen: return
        seen.add(key)
        item = by_name.get(key)
        oracle = extract_oracle_function(oracle_source, current)
        if item is None:
            missing.add(current)
        if oracle is None:
            if item is None: return
            raise ValueError(f"oracle definition missing or ambiguous: {current}")
        oracles[key] = oracle
        dependencies = _known_calls(oracle, names)
        if item is not None:
            dependencies |= _known_calls(item["abl"], names)
        for dependency in sorted(dependencies):
            if dependency != key:
                visit(dependency)

    visit(name)
    rec_sources = [item["abl"] for item in sorted(decoded, key=lambda item: item["block_offset"]) if item["name"].casefold() in seen]
    # Oracle functions in the decoded block order, then missing definitions. No
    # harness is run when a dependency is not decoded.
    ora_sources = [oracles[item["name"].casefold()] for item in sorted(decoded, key=lambda item: item["block_offset"]) if item["name"].casefold() in oracles]
    ora_sources.extend(oracles[key] for key in sorted(oracles) if key not in by_name)
    return rec_sources, ora_sources, sorted(missing, key=str.casefold)


def _procedure_reachable_sources(name: str, decoded_functions: list[dict], decoded_procedures: list[dict],
                                 oracle_source: str) -> tuple[list[str], list[str], list[str], list[str], list[str]]:
    """Return reachable REC/ORA unit sources, undecoded deps, missing oracles, LIKE adaptations."""
    known_functions = [item["name"] for item in decoded_functions]
    known_procedures = [item["name"] for item in decoded_procedures]
    known_names = list(dict.fromkeys([*known_functions, *known_procedures]))
    decoded_by_name = {item["name"].casefold(): ("FUNCTION", item) for item in decoded_functions if item["status"] == "decoded"}
    decoded_by_name.update({item["name"].casefold(): ("PROCEDURE", item) for item in decoded_procedures if item["status"] == "decoded"})
    all_functions = {item["name"].casefold(): item for item in decoded_functions}
    all_procedures = {item["name"].casefold(): item for item in decoded_procedures}
    oracle_functions = {key: source for key, item in all_functions.items()
                        if (source := extract_oracle_function(oracle_source, item["name"])) is not None}
    oracle_procedures = {key: source for key, item in all_procedures.items()
                         if (source := extract_oracle_procedure(oracle_source, item["name"])) is not None}

    def references(source: str) -> set[str]:
        refs = set(_known_calls(source, known_functions))
        if known_procedures:
            refs.update(m.group(1).casefold() for m in re.finditer(
                rf"\bRUN\s+({_name_pattern(known_procedures)})(?![A-Za-z0-9_-])", _code_mask(source), re.I
            ))
        return refs

    pending, seen = [name.casefold()], set()
    rec, ora, missing_decoded, no_oracle, adapted = {}, {}, set(), set(), []
    while pending:
        key = pending.pop()
        if key in seen: continue
        seen.add(key)
        decoded_unit = decoded_by_name.get(key)
        if decoded_unit is None:
            missing_decoded.add(key); continue
        kind, item = decoded_unit
        oracle_unit = (oracle_functions if kind == "FUNCTION" else oracle_procedures).get(key)
        if oracle_unit is None:
            no_oracle.add(item["name"]); continue
        if kind == "PROCEDURE":
            oracle_unit, changed = adapt_oracle_procedure(oracle_unit, item["name"], item.get("parameters", []))
            adapted.extend(changed)
        rec[key], ora[key] = item["abl"], oracle_unit
        pending.extend(sorted((references(item["abl"]) | references(oracle_unit)) - seen))
    ordered = sorted(rec, key=lambda key: decoded_by_name[key][1].get("block_offset") or 0)
    rec_sources = [rec[key] for key in ordered]
    ora_sources = [ora[key] for key in ordered]
    return rec_sources, ora_sources, sorted(missing_decoded), sorted(no_oracle), adapted


def _run_procedure_harness(item: dict, *, decoded_functions: list[dict], decoded_procedures: list[dict],
                           oracle_source: str | None, out: Path, work: Path, config: openedge.OpenEdgeConfig,
                           compilation: dict, stop_on_failure: bool = False) -> None:
    if oracle_source is None:
        item.update(behaviour="no-oracle", no_oracle=[item["name"]]); return
    rec_sources, ora_sources, missing, no_oracle, adapted = _procedure_reachable_sources(
        item["name"], decoded_functions, decoded_procedures, oracle_source
    )
    if missing:
        item.update(behaviour="dependency-not-decoded", dependencies=missing); return
    if no_oracle:
        item.update(behaviour="no-oracle", no_oracle=no_oracle); return
    if compilation.get("status") != "compiled":
        item["behaviour"] = "compile-failed"; return
    harness, vectors = build_program_harness(item["name"], "PROCEDURE", rec_sources, ora_sources,
                                             item.get("parameters", []), oracle_source=oracle_source)
    harness_bytes = _p_bytes(harness)
    harness_path = work / "harness.p"; harness_path.write_bytes(harness_bytes)
    (out / f"{item['name']}-harness.p").write_bytes(harness_bytes)
    item["harness_sha256"] = _hash(harness_bytes)
    item["oracle_adapted_like"] = adapted
    result_path, messages_path = work / "result.txt", work / "messages.txt"
    result_path.unlink(missing_ok=True); messages_path.unlink(missing_ok=True)
    environment = os.environ.copy()
    environment.update(DLC=str(config.dlc), WRKDIR=str(config.wrkdir),
                       PATH=str(config.dlc / "bin") + os.pathsep + environment.get("PATH", ""), PROPATH=str(work))
    args = [str(config.executable), "-b", "-p", str(harness_path), "-param", str(result_path) + "|" + str(messages_path),
            "-T", str(work / "temp"), "-cpinternal", "IBM850", "-cpstream", "IBM850"]
    try:
        process = subprocess.run(args, cwd=work, env=environment, capture_output=True,
                                 timeout=config.timeout_seconds, check=False, shell=False)
    except subprocess.TimeoutExpired as error:
        item.update(behaviour="run-failed", reason="harness timeout")
        if stop_on_failure: raise RuntimeError(f"{item['name']}: run-failed: harness timeout") from error
        return
    item["run_return_code"] = process.returncode
    item["run_stdout"] = process.stdout.decode("cp850", errors="replace")[-4000:]
    item["run_stderr"] = process.stderr.decode("cp850", errors="replace")[-4000:]
    item["compiler_warnings"] = _compiler_warnings(item["run_stdout"], item["run_stderr"])
    result_bytes = result_path.read_bytes() if result_path.is_file() else b""
    message_rows = messages_path.read_text(encoding="cp850").splitlines() if messages_path.is_file() else []
    try:
        if process.returncode: raise ValueError(f"harness exit code {process.returncode}")
        messages = parse_messages(message_rows, item["name"], len(vectors))
        item["calls"] = parse_harness_bytes(result_bytes, vectors, messages, item["name"])
    except (ValueError, KeyError) as error:
        item.update(behaviour="run-failed", reason=str(error), rows=result_bytes.decode("cp850", errors="replace"), message_rows=message_rows)
        if stop_on_failure: raise RuntimeError(f"{item['name']}: run-failed: {error}; raw rows: {result_bytes!r}; raw messages: {message_rows!r}") from error
        return
    item["counts"] = {status: sum(call["status"] == status for call in item["calls"])
                      for status in ("SAME", "SAME-ERROR", "DIFF")}
    item["counts"]["messages_equal"] = sum(call["messages_equal"] for call in item["calls"])
    item["counts"]["same_without_messages"] = sum(
        call["status"] == "SAME" and not call["messages_rec"] and not call["messages_ora"]
        for call in item["calls"]
    )
    item["behaviour"] = _unit_behaviour(item["calls"])
    if stop_on_failure and item["counts"]["DIFF"]:
        raise RuntimeError(f"{item['name']}: DIFF: " + repr([call for call in item["calls"] if call["status"] == "DIFF"]))


def run_function_gate(paths: list[Path], *, corpus_root: Path, output_dir: Path,
                      config: openedge.OpenEdgeConfig, oracle_filename: str | None = None,
                      stop_on_failure: bool = False) -> dict:
    if oracle_filename is not None and (not oracle_filename or oracle_filename in (".", "..") or
                                         "/" in oracle_filename or "\\" in oracle_filename or
                                         Path(oracle_filename).name != oracle_filename):
        raise ValueError("oracle_filename must be a single filename")
    if oracle_filename is not None and Path(oracle_filename).suffix.casefold() not in (".p", ".w"):
        raise ValueError("oracle_filename must use .p or .w source extension")
    corpus_root = corpus_root.resolve()
    output_dir = output_dir.resolve()
    assert_safe_output_directory(output_dir, corpus_root)
    openedge.validate_openedge_config(config)
    output_dir.mkdir(parents=True, exist_ok=False)
    summary = {"rule_id": function_decoder.RULE_ID, "rule_sha256": function_decoder.RULE_SHA256, "files": []}
    for path in sorted((Path(p).resolve() for p in paths), key=str):
        data = path.read_bytes()
        entry = {"r_code": str(path), "r_sha256": _hash(data), "functions": [], "procedures": [],
                 "no_oracle": [], "oracle_adapted_like": []}
        try:
            items = function_decoder.decode_functions(data)
        except Exception as error:
            entry.update(status="refused", reason=f"{type(error).__name__}: {error}")
            summary["files"].append(entry)
            continue
        try:
            procedure_items = function_decoder.decode_procedures(data)
        except Exception as error:
            entry["procedure_decode_error"] = f"{type(error).__name__}: {error}"
            procedure_items = []
        if not items and not procedure_items:
            if "procedure_decode_error" in entry:
                summary["files"].append(entry)
            continue
        entry["functions"] = [dict(item) for item in items]
        entry["procedures"] = [dict(item) for item in procedure_items]
        summary["files"].append(entry)
        decoded = [item for item in entry["functions"] if item["status"] == "decoded"]
        decoded_procedures = [item for item in entry["procedures"] if item["status"] == "decoded"]
        if not decoded and not decoded_procedures: continue
        try:
            relative = path.relative_to(corpus_root)
        except ValueError:
            if oracle_filename is not None:
                raise ValueError("explicit oracle filename requires R-code within the corpus")
            relative = Path(f"external-{_hash(str(path).encode('utf-8'))[:16]}") / path.name
        oracle_path, oracle_candidates = _select_oracle_path(path, corpus_root, oracle_filename)
        entry["oracle_path"] = str(oracle_path) if oracle_path is not None else None
        entry["oracle_candidates"] = [str(candidate) for candidate in oracle_candidates]
        if len(oracle_candidates) > 1:
            entry["oracle_selection"] = "ambiguous"
        elif oracle_path is None:
            entry["oracle_selection"] = "unmatched"
        else:
            entry["oracle_selection"] = "unique-basename"
        out = output_dir / relative.parent / relative.stem
        out.mkdir(parents=True, exist_ok=False)
        decoded_ordered = sorted(decoded, key=lambda item: item["block_offset"])
        procedures_ordered = sorted(decoded_procedures, key=lambda item: item["block_offset"])
        decoded_names = [item["name"] for item in decoded_ordered]
        prototypes = _forward_declarations([item["abl"] for item in decoded_ordered], decoded_names, "")
        source = "\n\n".join([*prototypes, *(item["abl"] for item in decoded_ordered),
                                *(item["abl"] for item in procedures_ordered)]) + "\n"
        source_bytes = _p_bytes(source)
        out_source = out / f"{path.stem}-reconstructed.p"
        out_source.write_bytes(source_bytes)
        entry["reconstructed_p_sha256"] = _hash(source_bytes)
        with tempfile.TemporaryDirectory(prefix="progress-function-gate-") as tmp:
            work = Path(tmp)
            (work / "temp").mkdir()
            reconstructed_path = work / out_source.name
            reconstructed_path.write_bytes(source_bytes)
            driver = work / "driver.p"
            driver.write_bytes(_p_bytes(openedge.controlled_driver_source("normal")))
            compilation = openedge._compile_one(reconstructed_path, driver, config, work)
            compilation.pop("r_code", None)
            entry["compilation"] = compilation
            oracle_source = oracle_path.read_bytes().decode("cp850") if oracle_path is not None and oracle_path.is_file() else None
            entry["oracle_sha256"] = _hash(oracle_path.read_bytes()) if oracle_source is not None else None
            for item in decoded:
                item["calls"] = []
                item["compiler_warnings"] = []
                oracle = extract_oracle_function(oracle_source, item["name"]) if oracle_source is not None else None
                if oracle is None:
                    item["behaviour"] = "no-oracle"
                    entry["no_oracle"].append(item["name"])
                    continue
                try:
                    rec_sources, ora_sources, missing = _dependency_sources(
                        item["name"], decoded, oracle_source,
                        [entry_item["name"] for entry_item in entry["functions"]],
                    )
                except ValueError as error:
                    item.update(behaviour="no-oracle", reason=str(error))
                    entry["no_oracle"].append(item["name"])
                    continue
                if missing:
                    item.update(behaviour="dependency-not-decoded", dependencies=missing)
                    try:
                        harness, _ = build_harness(item["name"], item["abl"], oracle,
                                                   _parameter_types(item["abl"]),
                                                   reconstructed_functions=rec_sources,
                                                   oracle_functions=ora_sources, oracle_source=oracle_source)
                        harness_bytes = _p_bytes(harness)
                        (out / f"{item['name']}-harness.p").write_bytes(harness_bytes)
                        item["harness_sha256"] = _hash(harness_bytes)
                    except (KeyError, ValueError, UnicodeEncodeError):
                        pass
                    continue
                if compilation.get("status") != "compiled":
                    item["behaviour"] = "compile-failed"
                    continue
                try:
                    types = _parameter_types(item["abl"])
                    harness, vectors = build_harness(item["name"], item["abl"], oracle, types,
                                                     reconstructed_functions=rec_sources,
                                                     oracle_functions=ora_sources, oracle_source=oracle_source)
                    harness_bytes = _p_bytes(harness)
                except (KeyError, ValueError, UnicodeEncodeError) as error:
                    item.update(behaviour="unsupported", reason=str(error))
                    continue
                harness_path = work / "harness.p"
                harness_path.write_bytes(harness_bytes)
                (out / f"{item['name']}-harness.p").write_bytes(harness_bytes)
                item["harness_sha256"] = _hash(harness_bytes)
                result_path = work / "result.txt"
                messages_path = work / "messages.txt"
                result_path.unlink(missing_ok=True)
                messages_path.unlink(missing_ok=True)
                environment = os.environ.copy()
                environment.update(DLC=str(config.dlc), WRKDIR=str(config.wrkdir), PATH=str(config.dlc / "bin") + os.pathsep + environment.get("PATH", ""), PROPATH=str(work))
                try:
                    process = subprocess.run([str(config.executable), "-b", "-p", str(harness_path), "-param", str(result_path) + "|" + str(messages_path), "-T", str(work / "temp"), "-cpinternal", "IBM850", "-cpstream", "IBM850"], cwd=work, env=environment, capture_output=True, timeout=config.timeout_seconds, check=False, shell=False)
                except subprocess.TimeoutExpired as error:
                    item.update(behaviour="run-failed", reason="harness timeout")
                    if stop_on_failure:
                        raise RuntimeError(f"{path}: {item['name']}: run-failed: harness timeout") from error
                    continue
                item["run_return_code"] = process.returncode
                item["run_stdout"] = process.stdout.decode("cp850", errors="replace")[-4000:]
                item["run_stderr"] = process.stderr.decode("cp850", errors="replace")[-4000:]
                item["compiler_warnings"] = _compiler_warnings(item["run_stdout"], item["run_stderr"])
                result_bytes = result_path.read_bytes() if result_path.is_file() else b""
                message_rows = messages_path.read_text(encoding="cp850").splitlines() if messages_path.is_file() else []
                try:
                    if process.returncode:
                        raise ValueError(f"harness exit code {process.returncode}")
                    messages = parse_messages(message_rows, item["name"], len(vectors))
                    item["calls"] = parse_harness_bytes(result_bytes, vectors, messages, item["name"])
                except (ValueError, KeyError) as error:
                    item.update(behaviour="run-failed", reason=str(error), rows=result_bytes.decode("cp850", errors="replace"), message_rows=message_rows)
                    if stop_on_failure:
                        raise RuntimeError(f"{path}: {item['name']}: run-failed: {error}; raw rows: {result_bytes!r}; raw messages: {message_rows!r}") from error
                    continue
                item["counts"] = {status: sum(call["status"] == status for call in item["calls"]) for status in ("SAME", "SAME-ERROR", "DIFF")}
                item["counts"]["messages_equal"] = sum(call["messages_equal"] for call in item["calls"])
                item["counts"]["same_without_messages"] = sum(
                    call["status"] == "SAME" and not call["messages_rec"] and not call["messages_ora"]
                    for call in item["calls"]
                )
                item["behaviour"] = _unit_behaviour(item["calls"])
                if stop_on_failure and item["counts"]["DIFF"]:
                    raise RuntimeError(f"{path}: {item['name']}: DIFF: " + repr([call for call in item['calls'] if call['status'] == 'DIFF']))
            for item in decoded_procedures:
                item.update(calls=[], compiler_warnings=[])
                try:
                    _run_procedure_harness(item, decoded_functions=entry["functions"],
                                           decoded_procedures=entry["procedures"], oracle_source=oracle_source,
                                           out=out, work=work, config=config, compilation=compilation,
                                           stop_on_failure=stop_on_failure)
                except (KeyError, ValueError, UnicodeEncodeError) as error:
                    item.update(behaviour="unsupported", reason=str(error))
                for adapted_name in item.get("oracle_adapted_like", []):
                    if adapted_name not in entry["oracle_adapted_like"]:
                        entry["oracle_adapted_like"].append(adapted_name)
                if item.get("behaviour") == "no-oracle":
                    entry["no_oracle"].extend(item.get("no_oracle", [item["name"]]))
    all_functions = [item for entry in summary["files"] for item in entry.get("functions", [])]
    all_procedures = [item for entry in summary["files"] for item in entry.get("procedures", [])]
    all_units = all_functions + all_procedures
    all_calls = [call for item in all_units for call in item.get("calls", [])]
    statuses = Counter(item["status"] for item in all_functions)
    procedure_statuses = Counter(item["status"] for item in all_procedures)
    behaviours = Counter(item.get("behaviour") for item in all_units if item["status"] == "decoded")
    calls = Counter(call["status"] for call in all_calls)
    no_oracle = sorted({(entry["r_code"], name) for entry in summary["files"] for name in entry.get("no_oracle", [])})
    adaptations = sorted({(entry["r_code"], name) for entry in summary["files"] for name in entry.get("oracle_adapted_like", [])})
    summary["oracle_adaptation_limit"] = "LIKE-to-AS preserves signature type only; field-derived INITIAL/FORMAT inheritance is not validated."
    summary["totals"] = {
        "files_with_decoded": sum(any(item["status"] == "decoded" for item in [*entry.get("functions", []), *entry.get("procedures", [])]) for entry in summary["files"]),
        "functions": dict(statuses), "procedures": dict(procedure_statuses),
        "refused_reasons": dict(Counter(item.get("reason", "unknown") for item in all_units if item["status"] == "refused")),
        "behaviours": dict(behaviours), "calls": {status: calls[status] for status in ("SAME", "SAME-ERROR", "DIFF")},
        "messages_equal": sum(call["messages_equal"] for call in all_calls),
        "no_oracle": [{"r_code": path, "unit": name} for path, name in no_oracle],
        "oracle_adapted_like": [{"r_code": path, "parameter": name} for path, name in adaptations],
        "compilations": dict(Counter(entry["compilation"]["status"] for entry in summary["files"] if "compilation" in entry)),
    }
    write_bytes_atomically(output_dir / "gate-summary.json", (json.dumps(summary, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return summary
