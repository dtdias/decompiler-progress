"""Generate ABL source from a :class:`DecodedProgram`.

The generator sees nothing but the decoded program: no original source, no manifest, no file path.
Every name and literal in the output comes from the R-code through :mod:`assign_decoder`. The
template (``INTEGER NO-UNDO`` declarations, a first procedure that only returns, one last procedure
with every statement) is an assumption listed in ``DecodedProgram.assumptions``; recompilation in
:mod:`recon` is what verifies it. Output is CRLF text meant to be written as CP850.
"""

from __future__ import annotations

from .assign_decoder import DecodedProgram

# The R-code stores source line numbers: the family has exactly one line before the first declaration.
# Its content is not recoverable, so the generator says so instead of inventing text.
LEADING_COMMENT = "/* Leading line: content not recoverable from the R-code. */"


def generate_source(program: DecodedProgram) -> str:
    """Return the reconstructed ``.p`` text for one decoded program."""
    if len(program.procedures) != 2:
        raise ValueError("the supported template has exactly two procedures")
    control, body = program.procedures
    lines = [LEADING_COMMENT]
    lines += [f"DEFINE VARIABLE {name} AS INTEGER NO-UNDO." for name in program.variables]
    lines += [f"PROCEDURE {control.name}:", "  RETURN.", "END PROCEDURE."]
    lines.append(f"PROCEDURE {body.name}:")
    lines += [f"  ASSIGN {statement.variable} = {statement.literal}." for statement in program.statements]
    lines.append("END PROCEDURE.")
    return "".join(f"{line}\r\n" for line in lines)
