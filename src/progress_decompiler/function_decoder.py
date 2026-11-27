"""Porte da regra congelada v13 (v12 + referencia de atributo 0x9D com objeto SESSION ou variavel-handle) com checagens de limite para OpenEdge 12.2.

v10 original SHA-256: 8B2C605BEB9ED35A5868B34F334136EAC8B6F0F70B83B8D18B26B974182B3421.
v11 SHA-256: 42F6CA1E8D875E3909C399DD999F7A70747B2B51EA193A48749A5C59A986CEB2.
v11 changes: codes 10 (HANDLE, equivalent to WIDGET-HANDLE) and 14 (COM-HANDLE); unsupported parameter
types refused upfront with the parameter index; handle operands refused in expressions; INITIAL ? is the
default for handles (non-unknown initial values refused).
v12 changes: ENTRY(n, list, delim) = opcode 0x54 with arity 3 (children in source order, delimiter must be
CHARACTER); CASE whose record has no WHEN entries (first == 0): empty CASE or OTHERWISE-only, with the word at
record+0x24 equal to zero (non-zero exit pointer refused).
v13 changes: expression opcode 0x9D arity 2 (32-byte node) = attribute reference OBJECT:ATTRIBUTE. Layout
(stage 34 controlled OpenEdge 12.2 compiles): sub-record A at +16 (attribute id u16 at +18, tag byte +20 == 0x08);
sub-record B at +24 (u16 object word, flag u16 at +30): SESSION = word 20 with flag 0x7D; handle variable =
word is a pool offset to a reference node (type 10, arity 1, opcode 0x22) with flag 0x7F. Rendered only for
attribute ids present in ATTR_TABLE (compile-verified names); other ids, objects, and handle-valued results refused
with named reasons. Arity 3 and other layouts keep the v12 refusal.
"""
import re, struct

RULE_ID = "function-decoder-v14"
APPLY_OPCODE = 0x1016
RULE_SHA256 = "3DA9AF58B96C32417640F4FE5AA7DEEC19ACED0F436C078E309ABD7371CDF695"
MAX_EXPR_NODES = 1024
MAX_EXPR_TEXT = 64 * 1024

TYPES = {1: "CHARACTER", 2: "DATE", 3: "LOGICAL", 4: "INTEGER", 5: "DECIMAL", 10: "HANDLE", 14: "COM-HANDLE"}
# v11: R-code code 10 is shared by HANDLE and WIDGET-HANDLE (byte-identical in OpenEdge 12.2 controlled
# compilation). Rendering as HANDLE is EQUIVALENT, not identical; provenance records this per procedure.
HANDLE_CODE_EQUIVALENCE = {10: ("HANDLE", ("WIDGET-HANDLE",))}
HANDLE_TYPE_CODES = frozenset({10, 14})
UNARY = {0x7a: "TRIM", 0x2d: "CAPS", 0x2e: "LC", 0x17: "LENGTH", 0x1e: "INTEGER", 0x1f: "STRING", 0x48: "ASC", 0x47: "CHR", 0xa4: "LEFT-TRIM", 0xa5: "RIGHT-TRIM", 0x08: "ABSOLUTE", 0x21: "DECIMAL", 0x8a: "NUM-ENTRIES", 0x1a: "MONTH", 0x1b: "DAY", 0x1c: "YEAR", 0x1d: "WEEKDAY"}
NARY = {0x16: ("SUBSTRING", 3), 0x18: ("INDEX", 2), 0xa6: ("REPLACE", 3)}
NARY2 = {0x7a: "TRIM", 0x54: "ENTRY", 0x53: "LOOKUP", 0x55: "FILL", 0x7c: "R-INDEX", 0x0b: "ROUND", 0x0c: "TRUNCATE"}
# v12: ENTRY also accepts arity 3 (explicit delimiter). Other NARY2 opcodes keep arity 2 only.
NARY2_ARITY = {0x54: (2, 3)}
REVERSED_ARGS = {0xa6}  # REPLACE children are stored in reverse argument order (observed expr-17/expr-17b)
# v13: attribute reference (opcode 0x9D). Keys: (object kind, attribute id) -> (name, result type code).
# Ids and names come only from controlled OpenEdge 12.2 compiles (expr-34 synthetic evidence). WIDTH-CHARS
# (compiled as type 4) is deliberately absent: its declared type is not verified by this evidence.
ATTR_REF_OPCODE = 0x9D
ATTR_OBJECT_SESSION_WORD = 20
ATTR_OBJECT_SESSION_FLAG = 0x7D
ATTR_OBJECT_VAR_FLAG = 0x7F
ATTR_TABLE = {
    ("SESSION", 0x47A4): ("DISPLAY-TYPE", 1),
    ("SESSION", 0x07C8): ("TEMP-DIRECTORY", 1),
    ("SESSION", 0x0799): ("PARAMETER", 1),
    ("SESSION", 0x07CC): ("CPINTERNAL", 1),
    ("SESSION", 0x0BF4): ("NUMERIC-DECIMAL-POINT", 1),
    ("SESSION", 0x07CA): ("DATE-FORMAT", 1),
    ("SESSION", 0x07A7): ("BATCH-MODE", 3),
    ("SESSION", 0x07C2): ("DATA-ENTRY-RETURN", 3),
    ("VAR", 0x4202): ("SCREEN-VALUE", 1),
    ("VAR", 0x4782): ("LABEL", 1),
    ("VAR", 0x028A): ("NAME", 1),
    ("VAR", 0x0005): ("TYPE", 1),
    ("VAR", 0x0003): ("SENSITIVE", 3),
    ("VAR", 0x408C): ("FIRST-CHILD", 10),
    ("VAR", 0x4089): ("NEXT-SIBLING", 10),
    ("VAR", 0x01BD): ("FRAME", 10),
}


def tname(t):
    if t not in TYPES: raise Refused(f"unsupported data type {t!r}")
    return TYPES[t]
BIN = {0x00: "+", 0x01: "-", 0x02: "*", 0x03: "/", 0x0d: ">", 0x0e: "<", 0x0f: "=", 0x10: "<>", 0x11: ">=", 0x12: "<=", 0x14: "AND", 0x15: "OR", 0x27: "MODULO", 0x38: "BEGINS", 0x19: "MATCHES"}


RECORD_SIZE = {0x4F: 32, 0x9B: 32, 0x9D: 56, 0x9C: 48}  # v3 flat sizes; v4 parses structurally


class Refused(Exception):
    pass


class RCode:
    def __init__(self, d):
        self.d = d
        if len(d) < 0x5C: raise Refused("header out of bounds")
        t = self.u32(0x38) + 88
        if t + 32 > len(d): raise Refused("descriptor table out of bounds")
        self.A, self.B, _, _, self.sA, self.sB, _, _ = (self.u32(t + 4 * i) for i in range(8))
        self.tail = self.u32(0x50)
        if not (0 < self.tail <= len(d)): raise Refused("tail out of bounds")
        self.k = len(d) - self.tail
        self.pool = self.B + self.k
        self.stmt_base = self.A + self.k + 4
        self.txs = d.find(b"TXS\x00")

    def u8(self, o):
        if not 0 <= o < len(self.d): raise Refused(f"u8 out of bounds {o}")
        return self.d[o]

    def bytes_at(self, o, size):
        if not 0 <= o <= len(self.d) or not 0 <= size <= len(self.d) - o:
            raise Refused(f"bytes out of bounds {o} size {size}")
        return self.d[o:o + size]

    def u16(self, o):
        if not 0 <= o <= len(self.d) - 2: raise Refused(f"u16 out of bounds {o}")
        return struct.unpack_from("<H", self.d, o)[0]

    def u32(self, o):
        if not 0 <= o <= len(self.d) - 4: raise Refused(f"u32 out of bounds {o}")
        return struct.unpack_from("<I", self.d, o)[0]

    def i64(self, o):
        if not 0 <= o <= len(self.d) - 8: raise Refused(f"i64 out of bounds {o}")
        return struct.unpack_from("<q", self.d, o)[0]

    def signatures(self):
        out = {}
        for m in re.finditer(rb"FUNC ([A-Za-z0-9_\-]+) ([^\x00]*)\x00", self.d):
            name = m.group(1).decode("cp850")
            parts = m.group(2).decode("cp850").split(",")
            if len(parts) < 2 or not parts[1].split(): raise Refused(f"signature {m.group(2)!r}")
            ret = int(parts[1].split()[0])
            params = []
            plist = [p for p in parts[2:]] if len(parts) > 2 else []
            if plist == [""]: plist = []
            for p in plist:
                f = p.split()
                if len(f) != 4: raise Refused(f"param spec {p!r}")
                params.append({"mode": int(f[0]), "name": f[1], "type": int(f[2]), "extent": int(f[3])})
            # parts[1] = '<x> <mode?>' first param mode is merged with second field; re-parse robustly
            out.setdefault(name, []).append({"ret": ret, "raw": m.group(2).decode("cp850"), "params": params})
        return out

    def expr(self, o, names, depth=0):
        """Decode one expression with bounded work; TXS string extent remains unproven (file-bounded only)."""
        if depth == 0:
            self._expr_budget = {"nodes": 0, "text": 0, "seen": set()}
            self._expr_type_cache = {}
        budget = getattr(self, "_expr_budget", None)
        if budget is None:
            budget = self._expr_budget = {"nodes": 0, "text": 0, "seen": set()}
        if o in budget["seen"]:
            raise Refused(f"expression node revisited at {o}")
        budget["seen"].add(o)
        budget["nodes"] += 1
        if budget["nodes"] > MAX_EXPR_NODES:
            raise Refused("expression node budget exceeded")
        result = self._expr_node(o, names, depth)
        expected = self._infer_expr_type(o, names, depth)
        if expected is not None and not self._type_compatible(self.u8(o), expected):
            raise Refused(f"expression result type {self.u8(o)} != inferred type {expected} at {o}")
        if len(result) > MAX_EXPR_TEXT - budget["text"]:
            raise Refused("expression text budget exceeded")
        budget["text"] += len(result)
        return result

    @staticmethod
    def _type_compatible(external, expected):
        return external == expected or (external == 5 and expected == 4)

    def _infer_expr_type(self, o, names, depth=0):
        cache = getattr(self, "_expr_type_cache", None)
        if cache is None:
            cache = self._expr_type_cache = {}
        if o in cache:
            return cache[o]
        if depth > 64:
            raise Refused("expression too deep during type inference")
        op, arity = self.u8(o + 2), self.u8(o + 1)
        children = []
        if op == 0xED:
            ix = self.u32(o + 0x10)
            if ix >= len(getattr(self, "callees", [])):
                raise Refused(f"call to unknown function index {ix}")
            callee = self.callees[ix]
            result = getattr(self, "_callee_rets", {}).get(callee)
            if result is None:
                raise Refused(f"call return signature unavailable for {callee}")
        elif op == 0x25:
            result = self.u8(o + 19)
        elif op == 0x22:
            key = self._fk(self.u16(o + 16), self.u16(o + 18), f"reference outside function frame at {o}")
            payload = self.u16(o + 20)
            declared = (getattr(self, "_param_types", {}) or {}).get(key,
                        (getattr(self, "_locals", {}) or {}).get(key))
            if declared is None:
                # First local reference establishes its declared type in v10.
                declared = payload
            if payload != declared:
                raise Refused(f"reference payload type {payload} != declared type {declared} at {o}")
            result = declared
        elif op == 0x98:
            result = 1
        elif op == 0xC3 and arity == 0:
            result = 1
        elif op == ATTR_REF_OPCODE and arity == 2:
            result = self.u8(o)
        else:
            if op in BIN or op in UNARY or op in NARY or op in NARY2 or op in (0x13, 0x05):
                children = [o + self.u16(o + 8 + 2 * j) for j in range(arity)]
                child_types = [self._infer_expr_type(child, names, depth + 1) for child in children]
                if any(t in HANDLE_TYPE_CODES for t in child_types):
                    raise Refused(f"handle operand of opcode {op:#x} not supported at {o}")
            else:
                child_types = []
            if op in (0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12):
                if len(child_types) == 2:
                    a, b = child_types
                    if a is not None and b is not None and not ((a in (4, 5) and b in (4, 5)) or a == b):
                        raise Refused(f"comparison operands have incompatible types {a} and {b} at {o}")
                result = 3
            elif op in (0x13, 0x14, 0x15):
                if any(t is not None and t != 3 for t in child_types):
                    raise Refused(f"logical operator operand is not LOGICAL at {o}")
                result = 3
            elif op in (0x38, 0x19):
                result = 3
            elif op == 0x00 and len(child_types) == 2:
                a, b = child_types
                if a == b == 1:
                    result = 1
                elif a in (4, 5) and b in (4, 5):
                    result = 4 if a == b == 4 else 5
                elif (a, b) in ((2, 4), (4, 2)):
                    result = 2
                else:
                    if a is not None and b is not None:
                        raise Refused(f"+ operands have unsupported types {a} and {b} at {o}")
                    result = None
            elif op == 0x01 and len(child_types) == 2:
                a, b = child_types
                if a in (4, 5) and b in (4, 5):
                    result = 4 if a == b == 4 else 5
                elif (a, b) == (2, 4):
                    result = 2
                elif a is not None and b is not None:
                    raise Refused(f"- operands have unsupported types {a} and {b} at {o}")
                else:
                    result = None
            elif op == 0x02 and len(child_types) == 2:
                a, b = child_types
                if a in (4, 5) and b in (4, 5):
                    result = 4 if a == b == 4 else 5
                elif a is not None and b is not None:
                    raise Refused(f"* operands have unsupported types {a} and {b} at {o}")
                else:
                    result = None
            elif op == 0x03 and len(child_types) == 2:
                a, b = child_types
                if a not in (4, 5) or b not in (4, 5):
                    if a is not None and b is not None:
                        raise Refused(f"/ operands have unsupported types {a} and {b} at {o}")
                result = 5
            elif op == 0x27:
                result = 4
            elif op == 0x05 and len(child_types) == 1:
                result = child_types[0]
            elif op in UNARY:
                name = UNARY[op]
                if name in ("TRIM", "CAPS", "LC", "STRING", "CHR", "LEFT-TRIM", "RIGHT-TRIM"):
                    result = 1
                elif name in ("LENGTH", "INTEGER", "ASC", "NUM-ENTRIES", "MONTH", "DAY", "YEAR", "WEEKDAY"):
                    result = 4
                elif name == "DECIMAL":
                    result = 5
                elif name == "ABSOLUTE":
                    result = child_types[0] if child_types else None
                else:
                    result = None
            elif op in NARY:
                result = {"SUBSTRING": 1, "INDEX": 4, "REPLACE": 1}.get(NARY[op][0])
            elif op in NARY2:
                name = NARY2[op]
                if name == "ENTRY" and len(child_types) == 3 and child_types[2] not in (None, 1):
                    raise Refused(f"ENTRY delimiter type {child_types[2]} != CHARACTER at {o}")
                if name in ("TRIM", "ENTRY", "FILL"):
                    result = 1
                elif name in ("LOOKUP", "R-INDEX"):
                    result = 4
                elif name == "ROUND":
                    result = 5
                elif name == "TRUNCATE":
                    # Frozen-v10 corpus has one DECIMAL-signature node with INTEGER root; do not tighten.
                    result = self.u8(o)
                else:
                    result = None
            else:
                result = None
        cache[o] = result
        return result

    def _expr_node(self, o, names, depth=0):
        if depth > 64: raise Refused("expression too deep")
        pool_end = min(self.pool + self.sB, len(self.d))
        if not (self.pool <= o and o + 8 <= pool_end): raise Refused(f"node outside pool {o}")
        size = self.u16(o + 6)
        if size < 8 or o + size > pool_end: raise Refused(f"node outside pool {o}")
        rtype, arity, op = self.u8(o), self.u8(o + 1), self.u8(o + 2)
        minima = {0x25: 24, 0x98: 24, 0x22: 24, 0xED: 0x1C}
        if op in minima and size < minima[op]: raise Refused(f"truncated opcode {op:#x} node at {o}")
        if op == 0x25:
            dtype, flags = self.u8(o + 19), self.u16(o + 22)
            if dtype == 5:
                if flags == 0x02:
                    self._check_expr_payload_type("constant", rtype, dtype)
                    return "?"
                if size < 27: raise Refused(f"truncated decimal constant at {o}")
                sign, nd, scale = self.u8(o + 24), self.u8(o + 25), self.u8(o + 26)
                if sign not in (0, 1) or 27 + nd > size or scale > nd and nd: raise Refused(f"decimal constant at {o}")
                raw_digits = self.bytes_at(o + 27, nd)
                digits = "".join(str(x) for x in raw_digits)
                if any(x > 9 for x in raw_digits): raise Refused(f"decimal digit at {o}")
                self._check_expr_payload_type("constant", rtype, dtype)
                if nd == 0: return "0.0"
                ip, fp = (digits[:nd - scale] or "0"), digits[nd - scale:]
                txt = ip + ("." + fp if scale else "")
                return ("-" if sign == 0 else "") + txt
            if flags & 0x02:
                self._check_expr_payload_type("constant", rtype, dtype)
                return "?"
            if dtype == 4:
                if size < 32: raise Refused(f"truncated integer constant at {o}")
                self._check_expr_payload_type("constant", rtype, dtype)
                return str(self.i64(o + 24))
            if dtype == 3:
                if size < 25: raise Refused(f"truncated logical constant at {o}")
                self._check_expr_payload_type("constant", rtype, dtype)
                return "TRUE" if self.u8(o + 24) else "FALSE"
            raise Refused(f"constant type {dtype:#x}")
        if op == 0xC3 and arity == 0: return "RETURN-VALUE"
        if op == 0xED:
            if arity != 3: raise Refused(f"call arity {arity}")
            callee, nargs = self.u32(o + 0x10), self.u32(o + 0x18)
            if nargs and size < 0x40: raise Refused(f"truncated call argument table at {o}")
            if callee >= len(self.callees): raise Refused(f"call to unknown function index {callee}")
            expected_type = getattr(self, "_callee_rets", {}).get(self.callees[callee])
            args, a = [], o + 0x40
            for j in range(nargs):
                if a + 8 > o + size: raise Refused(f"call argument outside node at {o}")
                arg_size = self.u16(a + 6)
                if arg_size < 8 or a + arg_size > o + size: raise Refused(f"call argument outside node at {o}")
                args.append(self.expr(a, names, depth + 1))
                a += arg_size
                if j < nargs - 1:
                    if a + 0x20 > o + size: raise Refused(f"call argument mode outside node at {a}")
                    if self.u32(a) != 1: raise Refused(f"call argument mode {self.u32(a)} at {a}")
                    a += 0x20
            if (a if nargs else o + 0x20) != o + size: raise Refused(f"call node size mismatch at {o}")
            if expected_type is not None and not self._type_compatible(rtype, expected_type):
                raise Refused(f"call result type {rtype} != signature type {expected_type}")
            if expected_type is None:
                raise Refused(f"call return signature unavailable for {self.callees[callee]}")
            return f"{self.callees[callee]}(" + ", ".join(args) + ")"
        if op == 0x98:
            if self.txs < 0: raise Refused(f"text segment missing for string at {o}")
            s = self.txs + self.u32(o + 16)
            length = self.u32(o + 20)
            if s < self.txs + 4 or s > len(self.d) or length > len(self.d) - s:
                raise Refused(f"string outside text segment at {o}")
            if length > MAX_EXPR_TEXT - getattr(self, "_expr_budget", {"text": 0})["text"]:
                raise Refused("expression text budget exceeded")
            if rtype != 1:
                raise Refused(f"string result type {rtype} != CHARACTER type 1")
            return '"' + self.bytes_at(s, length).decode("cp850").replace('"', '""') + '"'
        if op == 0x22:
            dtype = self.u16(o + 20)
            self._check_expr_payload_type("reference", rtype, dtype)
            key = self._fk(self.u16(o + 16), self.u16(o + 18), f"reference outside function frame at {o}")
            slot = key[1] if isinstance(key, tuple) else key
            if key not in names:
                if slot < 2 + getattr(self, "_nparams", 0) or not hasattr(self, "_locals"): raise Refused(f"unresolved slot {slot}")
                tname(self.u16(o + 20))
                self._new_local(key, self.u16(o + 20))
            return names[key]
        if op == ATTR_REF_OPCODE: return self._attr_ref(o, rtype, arity, size, names, depth)
        supported_children = (
            (op in BIN and arity == 2) or
            (op == 0x13 and arity == 1) or
            (op in UNARY and arity == 1) or
            (op == 0x05 and arity == 1) or
            (op in NARY2 and arity in NARY2_ARITY.get(op, (2,))) or
            (op in NARY and arity == NARY[op][1])
        )
        if not supported_children: raise Refused(f"opcode {op:#x}/{arity} at {o}")
        if size < 8 + 2 * arity: raise Refused(f"truncated child table at {o}")
        kids = []
        child_ranges = []
        for j in range(arity):
            child = o + self.u16(o + 8 + 2 * j)
            if child == o or child < o + 8 + 2 * arity or child + 8 > o + size:
                raise Refused(f"child outside node at {o}")
            child_size = self.u16(child + 6)
            if child_size < 8 or child + child_size > o + size:
                raise Refused(f"child outside node at {o}")
            if child <= o < child + child_size:
                raise Refused(f"child contains parent node at {o}")
            child_ranges.append((child, child + child_size))
            kids.append(child)
        child_ranges.sort()
        if any(left[1] > right[0] for left, right in zip(child_ranges, child_ranges[1:])):
            raise Refused(f"overlapping child nodes at {o}")
        if op in BIN and arity == 2:
            a, b = (self.expr(x, names, depth + 1) for x in kids)
            return f"({a} {BIN[op]} {b})"
        if op == 0x13 and arity == 1: return f"NOT {self.expr(kids[0], names, depth + 1)}"
        if op in UNARY and arity == 1: return f"{UNARY[op]}({self.expr(kids[0], names, depth + 1)})"
        if op == 0x05 and arity == 1: return f"(- {self.expr(kids[0], names, depth + 1)})"
        if op in NARY2 and arity in NARY2_ARITY.get(op, (2,)): return NARY2[op] + "(" + ", ".join(self.expr(x, names, depth + 1) for x in kids) + ")"
        if op in NARY and arity == NARY[op][1]:
            ordered = list(reversed(kids)) if op in REVERSED_ARGS else kids
            return NARY[op][0] + "(" + ", ".join(self.expr(x, names, depth + 1) for x in ordered) + ")"
        raise Refused(f"opcode {op:#x}/{arity} at {o}")

    def _attr_ref(self, o, rtype, arity, size, names, depth):
        """v13: OBJECT:ATTRIBUTE (opcode 0x9D, arity 2). Every check fails closed with a named reason."""
        if arity != 2 or size != 32 or self.u16(o + 8) != 16 or self.u16(o + 10) != 24:
            raise Refused(f"opcode {ATTR_REF_OPCODE:#x}/{arity} at {o}")
        if self.u8(o + 16) != 0 or self.u8(o + 17) != 0 or self.u8(o + 20) != 0x08:
            raise Refused(f"attribute reference tag not verified at {o}")
        attr_id = self.u16(o + 18)
        word, flag = self.u16(o + 24), self.u16(o + 30)
        if word == ATTR_OBJECT_SESSION_WORD and flag == ATTR_OBJECT_SESSION_FLAG:
            kind, obj = "SESSION", "SESSION"
        elif flag == ATTR_OBJECT_VAR_FLAG:
            target = self.pool + word
            if not (self.pool <= target and target + 8 <= len(self.d)):
                raise Refused(f"attribute object pointer outside pool at {o}")
            if not (self.u8(target) == 10 and self.u8(target + 1) == 1 and self.u8(target + 2) == 0x22):
                raise Refused(f"attribute object is not a handle reference at {o}")
            kind, obj = "VAR", self.expr(target, names, depth + 1)
        else:
            raise Refused(f"attribute object kind not verified at {o}")
        entry = ATTR_TABLE.get((kind, attr_id))
        if entry is None:
            raise Refused(f"attribute id {attr_id:#x} on {kind} not in verified table at {o}")
        name, expected = entry
        if rtype in HANDLE_TYPE_CODES:
            raise Refused(f"handle-valued attribute {name} not supported (v11 handle rule) at {o}")
        if rtype != expected:
            raise Refused(f"attribute {name} result type {rtype} != verified type {expected} at {o}")
        return f"{obj}:{name}"

    @staticmethod
    def _check_expr_payload_type(kind, external, internal):
        # Intentional v10 tightening: only preflight-observed DECIMAL←INTEGER promotion allowed.
        if external != internal and (external, internal) != (5, 4):
            raise Refused(f"{kind} root type {external} != payload type {internal}")

    def _is_sys(self, v):
        r = self.stmt_base + v
        return 0 < v and r + 8 <= len(self.d) and self.u32(r) == 0x4F and self.u32(r + 4) == 0xFFFFFFFF

    def _fields_ok(self, x):
        if x < 0 or x + 36 > len(self.d): return None
        user, s2, s1, s3 = (self.u32(x + k) for k in (4, 16, 20, 32))
        if s1 < s2 < s3 and all(self._is_sys(v) for v in (s1, s2, s3)) and user > s3: return user
        return None

    def _named_block(self, name):
        key = name.encode("cp850") + b"\x00"
        nf = ((len(key) + 7) // 8) * 8 + 8
        found = []
        for m in re.finditer(re.escape(key), self.bytes_at(self.A, self.sA)):
            b = self.A + m.start()
            if b == 0 or self.u8(b - 1) != 0: continue
            user = self._fields_ok(b + nf)
            if user is not None: found.append((b, user))
        return found

    def name_position(self, name):
        key = name.encode("cp850") + b"\x00"
        hits = [self.A + m.start() for m in re.finditer(re.escape(key), self.bytes_at(self.A, self.sA))
                if self.A + m.start() > 0 and self.u8(self.A + m.start() - 1) == 0]
        if len(hits) != 1: raise Refused(f"name {name}: {len(hits)} positions in segment A")
        return hits[0]

    def line_entry(self, name):
        key = name.encode("cp850") + b"\x00"
        nf = ((len(key) + 7) // 8) * 8
        lo, res = self.A + self.sA, []
        for m in re.finditer(re.escape(key), self.bytes_at(lo, len(self.d) - lo)):
            o = lo + m.start()
            if o < 8: continue
            cnt, idx = self.u32(o - 8), self.u32(o - 4)
            if not (1 <= cnt <= 100000) or o + nf + 4 * cnt > len(self.d): continue
            if any(self.bytes_at(o + len(key), nf - len(key))): continue
            lines = [self.u32(o + nf + 4 * j) for j in range(cnt)]
            if lines != sorted(lines) or len(set(lines)) != cnt or lines[0] == 0: continue
            res.append(lines)
        if len(res) != 1: raise Refused(f"line table entry for {name}: {len(res)} candidates")
        return res[0]

    def _structural_blocks(self):
        if getattr(self, "_sblocks", None) is None:
            self._sblocks = [x for x in range(self.A, self.A + self.sA - 40) if self._fields_ok(x) is not None]
        return self._sblocks

    def block(self, name):
        nf = ((len(name.encode("cp850")) + 1 + 7) // 8) * 8 + 8
        found = self._named_block(name)
        if len(found) == 1: return found[0]
        if found: raise Refused(f"action block for {name}: {len(found)} valid candidates")
        self.name_position(name)
        first = self.line_entry(name)[0]
        named_fields = set()
        for other in getattr(self, "_signames", []):
            for b, _u in self._named_block(other):
                named_fields.add(b + ((len(other.encode("cp850")) + 1 + 7) // 8) * 8 + 8)
        cands = [x for x in self._structural_blocks() if x not in named_fields
                 and self.u32(self.stmt_base + self._fields_ok(x) + 4) == first]
        if len(cands) != 1: raise Refused(f"action block for {name}: {len(cands)} unnamed candidates for line {first}")
        x = cands[0]
        return (x - nf, self._fields_ok(x))

    def frame_id(self, name):
        """Function frame header at sys3+0x20: u16 tag 2, u16 frame id, u32 self-pointer at +0x18."""
        b, _user = self.block(name)
        nf = ((len(name.encode("cp850")) + 1 + 7) // 8) * 8 + 8
        s3 = self.u32(b + nf + 32)
        h = self.stmt_base + s3 + 0x20
        if self.u16(h) != 2 or self.u32(h + 0x18) != s3 + 0x20:
            raise Refused(f"frame header for {name} not found")
        return self.u16(h + 2)

    PMODE = {1: (1, "INPUT"), 2: (2, "OUTPUT"), 3: (4, "INPUT-OUTPUT")}

    def proc_signatures(self):
        out = {}
        for m in re.finditer(rb"(?<=\x00)PROC ([A-Za-z0-9_\-]+) ([^\x00]*)\x00", self.d):
            name = m.group(1).decode("cp850")
            raw = m.group(2).decode("cp850")
            parts = raw.split(",")
            if len(parts) < 2 or parts[1] != "": raise Refused(f"procedure signature {m.group(2)!r}")
            params = []
            plist = parts[2:]
            if plist == [""]: plist = []
            for p in plist:
                f = p.split()
                if len(f) != 4: raise Refused(f"procedure param spec {p!r}")
                try: params.append({"mode": int(f[0]), "name": f[1], "type": int(f[2]), "extent": int(f[3])})
                except ValueError as error: raise Refused(f"procedure param spec {p!r}") from error
            out.setdefault(name, []).append({"params": params, "raw": raw})
        return out

    def proc_record(self, name):
        key = name.encode("cp850") + b"\x00"
        nf = ((len(key) + 7) // 8) * 8
        a0 = self.A + self.k
        hits = []
        for m in re.finditer(re.escape(key), self.bytes_at(a0, self.sA)):
            h = a0 + m.start()
            if h == 0 or self.u8(h - 1) != 0 or h + nf + 24 > a0 + self.sA: continue
            if self.u32(h + nf + 4) == h - self.stmt_base + 4: hits.append(h)
        if len(hits) != 1: raise Refused(f"procedure {name}: {len(hits)} name records")
        h = hits[0]
        if h + nf + 96 > a0 + self.sA: raise Refused(f"procedure {name}: record crosses segment A")
        f = [self.u32(h + nf + 4 * j) for j in range(6)]
        f8, f11 = self.u32(h + nf + 32), self.u32(h + nf + 44)
        if f[3] != 0 or (f[4] and f[5] and f[4] >= f[5]):
            raise Refused(f"procedure {name}: record shape {[hex(x) for x in f]}")
        if f[4] == 0 and f[5] == 0 and (f[2] or f11 or f8 < 0xE0):
            raise Refused(f"procedure {name}: area-less record shape")
        fu_id, fn_id, areas = self.u16(h + nf + 78), self.u16(h + nf + 80), self.u16(h + nf + 84)
        if areas != (1 if f[4] else 0) + (1 if f[5] else 0): raise Refused(f"procedure {name}: area count {areas}")
        if f[4] and f[5] and fu_id == fn_id: raise Refused(f"procedure {name}: equal area frames")
        self._rec_frames = (fu_id if f[4] else None, fn_id if f[5] else None)
        self._rec_end = f8
        return h, (f[4], f[5])

    def _proc_trailer(self, L, rel, gap=0x38):
        o = L + rel
        if rel <= 0 or o + 20 > len(self.d): return False
        f0, f1, f2, f3, f4 = (self.u32(o + 4 * j) for j in range(5))
        return f1 == 0 and f4 == rel + gap and f0 > f3 > f2 > f4

    def _undo_trailer(self, L, rel):
        o = L + rel
        if rel <= 0 or o + 0x30 > len(self.d): return False
        w0 = self.u32(o)
        return w0 > rel and all(self.u32(o + 4 * j) == 0 for j in range(1, 5)) and L + w0 + 0x10 <= len(self.d)

    def _proc_base_ok(self, L, trailer_rel):
        if L + 0xe0 > len(self.d) or self.u32(L + 0x60) != 0x80017FFF: return False
        for j, kind in enumerate((0xE865, 0xF752, 0xE5F6)):
            q = L + 0x80 + 0x20 * j
            if (self.u32(q), self.u32(q + 4), self.u32(q + 8), self.u32(q + 12), self.u32(q + 20)) != (0x4F, 0xFFFFFFFF, 0, 0, kind): return False
        fu, fn = trailer_rel
        if fn and not self._proc_trailer(L, fn, 0x40 if fu else 0x38): return False
        if fu and not self._undo_trailer(L, fu): return False
        return True

    def _run_words(self, p, n):
        if p < self.stmt_base or p + 4 * n > len(self.d):
            raise Refused(f"{self._fname}: RUN structure out of bounds at {p}")
        return [self.u32(p + 4 * j) for j in range(n)]

    def _run_name(self, e):
        o = self.pool + e
        pool_end = min(self.pool + self.sB, len(self.d))
        if e == 0 or e >= self.sB or o < self.pool or o + 0x20 > pool_end:
            raise Refused(f"{self._fname}: RUN name node bounds")
        if self.u8(o) != 1:
            raise Refused(f"{self._fname}: RUN name root type {self.u8(o)} != CHARACTER type 1")
        if self.u8(o + 1) != 1 or self.u8(o + 2) != 0x25 or self.u8(o + 19) != 1 or self.u16(o + 22) != 0:
            raise Refused(f"{self._fname}: RUN target is not a constant name")
        size, n = self.u16(o + 6), self.u16(o + 16)
        if n == 0 or 24 + n > size or o + size > pool_end:
            raise Refused(f"{self._fname}: RUN name length")
        return self.d[o + 24:o + 24 + n].decode("cp850")

    def _apply(self, pos, line):
        """v14: APPLY event TO target (statement record 0x1016, 32 bytes, flags 0).
        Layout (stage 37 rodada 0x1016-b, controlled OpenEdge 12.2 compiles): +12 = pool offset of the event
        expression (CHARACTER string node 0x98, read from TXS; or variable reference 0x22); +20/+26 = target:
        +20 == 5 with flag u16 +26 == 0x7D is THIS-PROCEDURE; flag 0x7F means +20 = pool offset of a handle
        reference (type 10, opcode 0x22). +28 must be 0 (second link field seen only in multi-APPLY procedures,
        not verified). Any other target (FRAME, SESSION, other flags) is refused with a named reason."""
        if self.u32(pos + 16) != 0 or self.u32(pos + 28) != 0:
            raise Refused(f"{self._fname}: APPLY record fields not verified at {pos}")
        ev_node = self.pool + self.u32(pos + 12)
        pool_end = min(self.pool + self.sB, len(self.d))
        if not (self.pool <= ev_node and ev_node + 8 <= pool_end):
            raise Refused(f"{self._fname}: APPLY event node outside pool at {pos}")
        ev_op = self.u8(ev_node + 2)
        if self.u8(ev_node) != 1 or ev_op not in (0x98, 0x22, 0x25):
            raise Refused(f"{self._fname}: APPLY event is not a CHARACTER string or variable at {pos}")
        if ev_op == 0x25:
            # Inline CHARACTER constant with the :U (convert) attribute: dtype 1 at +19, attribute byte 0x04 at +18,
            # length u16 at +16, payload at +24 (controlled compiles: "CLOSE":U, "CHOOSE":U, "X-EVT":U, "VALUE-CHANGED":U).
            size, n = self.u16(ev_node + 6), self.u16(ev_node + 16)
            if self.u8(ev_node + 18) != 0x04 or self.u8(ev_node + 19) != 1 or self.u16(ev_node + 22) != 0 \
                    or n == 0 or size < 24 + n or ev_node + size > pool_end:
                raise Refused(f"{self._fname}: APPLY inline constant not verified at {pos}")
            text = self.bytes_at(ev_node + 24, n).decode("cp850").replace('"', '""')
            event = f'"{text}":U'
        else:
            event = self.expr(ev_node, self._names)
        flag, word = self.u16(pos + 26), self.u32(pos + 20)
        if flag == 0x7D and word == 5:
            target = "THIS-PROCEDURE"
        elif flag == 0x7F:
            node = self.pool + word
            if not (self.pool <= node and node + 8 <= pool_end and self.u8(node) == 10 and self.u8(node + 1) == 1 and self.u8(node + 2) == 0x22):
                raise Refused(f"{self._fname}: APPLY handle target is not a handle reference at {pos}")
            target = self.expr(node, self._names)
        else:
            raise Refused(f"{self._fname}: APPLY target kind not verified (flag {flag:#x}) at {pos}")
        return ("APPLY", line, event, target), pos + 32

    def _run(self, pos, line):
        rel = lambda q: q - self.stmt_base
        w = self._run_words(pos, 14)
        if w[5] or w[6] or w[7] or w[8] != 1 or any(w[9:14]):
            raise Refused(f"{self._fname}: RUN record shape at {pos}")
        p = pos + 0x38
        if rel(p) != w[3]: raise Refused(f"{self._fname}: RUN name evaluation pointer at {pos}")
        ev = self._run_words(p, 6)
        if ev[0] != 0x33 or ev[1] != 0xFFFFFFFF or ev[2] or ev[4]:
            raise Refused(f"{self._fname}: RUN name evaluation record at {p}")
        target = self._run_name(ev[3])
        procs = getattr(self, "_proc_sigs", None)
        if procs is None:
            procs = self._proc_sigs = self.proc_signatures()
        hits = [n for n in procs if n.lower() == target.lower()]
        if len(hits) != 1 or len(procs[hits[0]]) != 1:
            raise Refused(f"{self._fname}: RUN target {target!r} is not exactly one internal procedure")
        callee = hits[0]
        cparams = procs[callee][0]["params"]
        if not cparams and w[4]: raise Refused(f"{self._fname}: RUN {callee} has arguments but the signature has none")
        links = [ev[5]]
        p += 0x18
        args, expect = [], w[4]
        k = 1
        while k <= len(cparams):
            if k > 64: raise Refused("RUN argument list too long")
            if rel(p) != expect: raise Refused(f"{self._fname}: RUN argument {k} descriptor pointer at {p}")
            dw = self._run_words(p, 10)
            mode = dw[0]
            if mode not in (1, 2, 4) or dw[1] != rel(p + 0x28) or dw[3] or dw[4] or (dw[5] & 0xFFFF) or any(dw[6:10]):
                raise Refused(f"{self._fname}: RUN argument {k} descriptor at {p}")
            if dw[2] != (0 if mode == 1 else rel(p + 0x40)):
                raise Refused(f"{self._fname}: RUN argument {k} store pointer at {p}")
            atype = dw[5] >> 16
            tname(atype)
            q = p + 0x28
            ew = self._run_words(q, 6)
            if ew[0] != 0x33 or ew[1] != 0xFFFFFFFF or ew[2] or ew[4] or ew[3] == 0:
                raise Refused(f"{self._fname}: RUN argument {k} evaluation at {q}")
            links.append(ew[5])
            o = self.pool + ew[3]
            # Intentional stricter-than-frozen-v10 check: reject implicit root-type coercion.
            if self.u8(o) != atype:
                raise Refused(f"{self._fname}: RUN argument {k} expression type {self.u8(o)} != descriptor type {atype}")
            if mode == 1:
                text = self.expr(o, self._names)
                p = q + 0x18
            else:
                if o + 24 > len(self.d) or self.d[o + 2] != 0x22:
                    raise Refused(f"{self._fname}: RUN OUTPUT argument {k} is not a variable")
                text = self.expr(o, self._names)
                st = self._run_words(q + 0x18, 12)
                if st[:3] != [0x24, line, 0] or st[3] != rel(q + 0x48) or st[4:12] != [0, 1, 0, 0xFFFF, 0, 0x4FF, 0, 0]:
                    raise Refused(f"{self._fname}: RUN argument {k} store record at {q + 0x18}")
                bw = self._run_words(q + 0x48, 16)
                slot, rtype = self.u16(o + 18), self.u16(o + 20)
                if (bw[0] != 0x2000 or bw[1] not in (atype, 1 << 16 | atype) or bw[2] != slot
                        or bw[3] or bw[4] or bw[5] != slot << 16 or any(bw[6:12]) or bw[13] or bw[14] or ew[5]):
                    raise Refused(f"{self._fname}: RUN argument {k} store block at {q + 0x48}")
                if rtype != atype:
                    raise Refused(f"{self._fname}: RUN argument {k} target type {rtype} != {atype}")
                links[-1] = bw[15]
                p = q + 0x18 + 0x30 + 0x40
            args.append((mode, atype, text))
            expect = links[k - 1] if k - 1 < len(links) else 0
            k += 1
        for j, lk in enumerate(links):
            if j + 2 > len(args) and lk and lk < rel(p):
                raise Refused(f"{self._fname}: RUN argument link points inside the statement")
        if len(args) != len(cparams):
            raise Refused(f"{self._fname}: RUN {callee} with {len(args)} arguments, signature has {len(cparams)}")
        mmap = {1: 1, 2: 2, 3: 4}
        for (mode, atype, _text), cp in zip(args, cparams):
            if mmap.get(cp["mode"]) != mode or cp["type"] != atype or cp["extent"] != 0:
                raise Refused(f"{self._fname}: RUN {callee} argument does not match the callee signature")
        kw = {1: "INPUT", 2: "OUTPUT", 4: "INPUT-OUTPUT"}
        return ("RUN", line, callee, [(kw[m], text) for m, _atype, text in args]), p

    def _proc_entries(self, L, sig, name):
        q, entries = L + 0xe0, []
        for j, p in enumerate(sig["params"]):
            if p["extent"] != 0 or p["mode"] not in self.PMODE: raise Refused(f"{name}: unsupported parameter {p}")
            tname(p["type"])
            if q + 0x38 > len(self.d): raise Refused(f"{name}: parameter entry {j} out of bounds")
            if self.u32(q + 24) != q - L: raise Refused(f"{name}: parameter entry {j} self pointer")
            last = j == len(sig["params"]) - 1
            nxt = self.u32(q + 12)
            if nxt != (0 if last else q - L + 0x48): raise Refused(f"{name}: parameter entry {j} next pointer {nxt:#x}")
            if self.u8(q + 7) != p["type"] or self.u32(q + 20) != self.PMODE[p["mode"]][0]: raise Refused(f"{name}: parameter entry {j} type/mode mismatch")
            if self.u32(q + 36) != p["type"] << 8: raise Refused(f"{name}: parameter entry {j} type word")
            entries.append((self.u16(q), self.u16(q + 2)))
            q += 0x38
        frames = sorted({fr for _, fr in entries})
        for fr in frames:
            slots = [sl for sl, f_ in entries if f_ == fr]
            if len(set(slots)) != len(slots) or slots != sorted(slots) or min(slots) < 2: raise Refused(f"{name}: parameter slots/frames {entries}")
        if len(frames) > 2: raise Refused(f"{name}: parameter frames {frames}")
        return entries, frames, q

    def _undo_values(self, L, fu):
        w0 = self.u32(L + fu); size = self.u32(L + fu + 0x2C)
        p, end = L + w0 - 3, L + w0 - 3 + size - 1
        if size < 1 or size > 0x10000 or end + 1 > len(self.d): raise Refused(f"{self._fname}: UNDO initial list size {size}")
        if self.u8(end) != 0: raise Refused(f"{self._fname}: UNDO initial list terminator")
        items = []
        while p < end:
            n = self.u8(p)
            if n == 0xFD: items.append(("?",)); p += 1; continue
            if p + 1 + n > end: raise Refused(f"{self._fname}: UNDO initial item overrun at {p}")
            items.append((self.bytes_at(p + 1, n),)); p += 1 + n
            if len(items) > 4096: raise Refused("UNDO initial list too long")
        if p != end: raise Refused(f"{self._fname}: UNDO initial list size mismatch")
        return items

    def _undo_value(self, item, dtype):
        if item == ("?",): return "?"
        b = item[0]
        if not b: return {4: "0", 3: "FALSE", 1: '""', 5: "0.0", 2: "?", 10: "?", 14: "?"}[dtype]
        if dtype == 4:
            if len(b) > 8: raise Refused("UNDO INTEGER initial too long")
            return str(int.from_bytes(b, "big", signed=True))
        if dtype == 1: return '"' + b.decode("cp850").replace('"', '""') + '"'
        if dtype == 3:
            if len(b) != 1 or b[0] not in (0, 1): raise Refused("UNDO LOGICAL initial")
            return "TRUE" if b[0] else "FALSE"
        raise Refused(f"UNDO initial value for type {dtype} not supported")

    def _proc_areas(self, L, trailers, entries, sig, name):
        fu, fn = trailers; Fu, Fn = self._rec_frames; out = {}
        if fn:
            t = L + fn; tbl, f2 = self.u32(t + 16), self.u32(t + 8)
            if f2 < tbl or (f2 - tbl) % 0x18: raise Refused(f"{name}: NO-UNDO variable table bounds")
            out[Fn] = ("n", (f2 - tbl) // 0x18)
        if fu: out[Fu] = ("u", len(self._undo_values(L, fu)))
        for (slot, frame), p in zip(entries, sig["params"]):
            if frame not in out: raise Refused(f"{name}: parameter {p['name']} in frame {frame} outside procedure areas {sorted(out)}")
            if slot > out[frame][1] + 1: raise Refused(f"{name}: parameter {p['name']} slot {slot} beyond area")
        return out

    def _proc_inits(self, L, trailers, psig):
        fu, fn = trailers; defaults = {4: "0", 3: "FALSE", 1: '""', 5: "0.0", 2: "?", 10: "?", 14: "?"}
        uvals = self._undo_values(L, fu) if fu else []
        tbl = L + self.u32(L + fn + 16) if fn else None
        def value(frame, slot, dtype):
            if self._frames[frame][0] == "n": return self._vt_value(tbl + 6 + 0x18 * (slot - 2), dtype)
            if slot - 2 >= len(uvals): raise Refused(f"{self._fname}: UNDO slot {slot} without initial item")
            return self._undo_value(uvals[slot - 2], dtype)
        out = {}
        for p in psig["params"]:
            v = value(p["frame"], p["slot"], p["type"])
            if v != defaults.get(p["type"]): out[(p["frame"], p["slot"])] = v
        for (frame, slot), dtype in self._locals.items():
            v = value(frame, slot, dtype)
            if v != defaults.get(dtype): out[(frame, slot)] = v
        return out

    def proc_base(self, name, sig, trailer_rel):
        first_line = self.line_entry(name)[0]
        cands = []
        for L in range(self.stmt_base, len(self.d) - 0xe0, 4):
            try:
                if self.u32(L + 0x60) != 0x80017FFF or not self._proc_base_ok(L, trailer_rel): continue
                _entries, _frames, start = self._proc_entries(L, sig, name)
                old = self.stmt_base; self.stmt_base = L
                try: line = self._line_at(start)
                finally: self.stmt_base = old
                if line == first_line: cands.append(L)
            except Refused:
                continue
        if len(cands) != 1: raise Refused(f"procedure {name}: {len(cands)} code base candidates")
        return cands[0]

    def procedure(self, name, sig):
        if getattr(self, "callees", None) is None: self.prepare_callees(self.signatures())
        _rec, trailer_rel = self.proc_record(name)
        for j, p in enumerate(sig["params"]):
            if p["type"] not in TYPES: raise Refused(f"procedure {name}: unsupported data type {p['type']} in parameter {j + 1}")
        L = self.proc_base(name, sig, trailer_rel)
        entries, _frames, start = self._proc_entries(L, sig, name)
        saved = self.stmt_base; self.stmt_base = L
        try:
            self._fname = name
            self._frames = self._proc_areas(L, trailer_rel, entries, sig, name)
            self._frame = None
            names = {(fr, slot): p["name"] for (slot, fr), p in zip(entries, sig["params"])}
            self._param_types = {(fr, slot): p["type"] for (slot, fr), p in zip(entries, sig["params"])}
            self._names, self._locals, self._fname, self._nparams = names, {}, name, 0
            self._proc = True
            self._blockid, self._stack, self._labels, self._ends = 0, [], set(), []
            self._statement_offsets = []
            body_end = L + (trailer_rel[0] or trailer_rel[1] or self._rec_end)
            body, trailer = self._seq(start, None, 0, until=body_end)
            if trailer != body_end: raise Refused(f"{name}: body does not end at the record trailer")
            if not body: raise Refused(f"{name}: empty procedure body")
            def check_reach(seq):
                for j, st in enumerate(seq):
                    if st[0] in ("RETURN", "PRETURN", "LEAVE", "NEXT") and j != len(seq) - 1: raise Refused(f"{name}: unreachable statement after {st[0]} (line {st[1]})")
                    if st[0] in ("DO", "DOTO", "WHILE", "REPEAT"): check_reach(st[3])
                    elif st[0] == "IF": check_reach([st[3]]); check_reach([st[4]] if st[4] is not None else [])
                    elif st[0] == "CASE":
                        for _v, b in st[3]: check_reach([b])
                        if st[4] is not None: check_reach([st[4]])
            check_reach(body)
            psig = {"params": [dict(p, slot=slot, frame=fr, area=self._frames[fr][0]) for (slot, fr), p in zip(entries, sig["params"])]}
            inits = self._proc_inits(L, trailer_rel, psig)
            areas = {k: self._frames[k[0]][0] for k in self._locals}
        finally:
            self.stmt_base = saved; self._proc = False; self._frames = None
        return {"kind": "PROCEDURE", "name": name, "params": psig["params"], "locals": self._locals, "areas": areas, "inits": inits, "body": body, "block": L, "labels": set(self._labels), "statement_offsets": list(self._statement_offsets)}

    def _proc_variable_table(self, trailer, psig):
        f4 = self.stmt_base + self.u32(trailer + 16)
        defaults = {4: "0", 3: "FALSE", 1: '""', 5: "0.0", 2: "?", 10: "?", 14: "?"}
        for p in psig["params"]: self._vt_value(f4 + 6 + 0x18 * (p["slot"] - 2), p["type"])
        inits = {}
        for slot, dtype in self._locals.items():
            val = self._vt_value(f4 + 6 + 0x18 * (slot - 2), dtype)
            if val != defaults.get(dtype): inits[slot] = val
        return inits

    def prepare_callees(self, sigs):
        self._signames = list(sigs)
        self._callee_rets = {name: entries[0]["ret"] for name, entries in sigs.items() if len(entries) == 1}
        blocks = []
        for n in sigs:
            try:
                blocks.append((self.name_position(n), n))
            except Refused:
                blocks.append((None, n))
        if any(b is None for b, _ in blocks):
            self.callees = []  # call index space unknown when any function block is missing -> calls refused
        else:
            self.callees = [n for _, n in sorted(blocks)]

    def function(self, name, sig):
        if getattr(self, "callees", None) is None:
            self.prepare_callees(self.signatures())
        blk, user = self.block(name)
        self._frame = self.frame_id(name)
        for p in sig["params"]:
            if p["mode"] != 1 or p["extent"] != 0: raise Refused(f"{name}: unsupported parameter {p}")
            tname(p["type"])
        tname(sig["ret"])
        names = {2 + i: p["name"] for i, p in enumerate(sig["params"])}
        self._param_types = {2 + i: p["type"] for i, p in enumerate(sig["params"])}
        self._names, self._locals, self._fname, self._nparams = names, {}, name, len(sig["params"])
        self._blockid, self._stack, self._labels, self._ends = 0, [], set(), []
        body, trailer = self._seq(self.stmt_base + user, None, 0)
        def check_reach(seq):
            for j, st in enumerate(seq):
                if st[0] in ("RETURN", "LEAVE", "NEXT") and j != len(seq) - 1:
                    raise Refused(f"{name}: unreachable statement after {st[0]} (line {st[1]})")
                if st[0] in ("DO", "DOTO", "WHILE", "REPEAT"): check_reach(st[3])
                elif st[0] == "IF":
                    check_reach([st[3]]); check_reach([st[4]] if st[4] is not None else [])
                elif st[0] == "CASE":
                    for _v, b in st[3]: check_reach([b])
                    if st[4] is not None: check_reach([st[4]])
        check_reach(body)
        def terminates(st):
            if st[0] == "RETURN": return True
            if st[0] == "IF": return st[4] is not None and terminates(st[3]) and terminates(st[4])
            if st[0] == "DO": return bool(st[3]) and terminates(st[3][-1])
            if st[0] == "CASE": return st[4] is not None and terminates(st[4]) and all(terminates(b) for _, b in st[3])
            return False
        if not body or not terminates(body[-1]): raise Refused(f"{name}: not every path ends with RETURN")
        inits = self._variable_table(trailer, sig)
        return {"name": name, "ret": sig["ret"], "params": sig["params"], "locals": self._locals, "inits": inits, "body": body, "block": blk, "labels": set(self._labels)}

    def _vt_value(self, pl, dtype):
        if self.u8(pl) != 0x04 or self.u8(pl + 1) != dtype or self.u16(pl + 2) != 0: raise Refused(f"variable table entry at {pl}")
        flags = self.u16(pl + 4)
        if flags == 0x02: return "?"
        if flags != 0: raise Refused(f"variable table flags {flags:#x} at {pl}")
        v = pl + 6
        if dtype == 4: return str(self.i64(v))
        if dtype == 3:
            if self.u8(v) not in (0, 1): raise Refused("logical init")
            return "TRUE" if self.u8(v) else "FALSE"
        if dtype == 1:
            n = self.u16(pl - 2)
            if n > 12: raise Refused("character init too long for inline entry")
            return '"' + self.bytes_at(v, n).decode("cp850").replace('"', '""') + '"'
        if dtype == 5:
            sign, nd, scale = self.u8(v), self.u8(v + 1), self.u8(v + 2)
            if sign not in (0, 1) or nd > 9 or (nd and scale > nd) or any(x > 9 for x in self.bytes_at(v + 3, nd)): raise Refused("decimal init")
            if nd == 0: return "0.0"
            digits = "".join(str(x) for x in self.bytes_at(v + 3, nd))
            ip, fp = (digits[:nd - scale] or "0"), digits[nd - scale:]
            return ("-" if sign == 0 else "") + ip + ("." + fp if scale else "")
        raise Refused(f"variable type {dtype}")

    def _variable_table(self, trailer, sig):
        f4 = self.stmt_base + self.u32(trailer + 16)
        defaults = {4: "0", 3: "FALSE", 1: '""', 5: "0.0", 2: "?", 10: "?", 14: "?"}
        for k, p in enumerate(sig["params"]):
            if self._vt_value(f4 + 6 + 0x18 * k, p["type"]) != "?": raise Refused("parameter entry is not unknown-valued")
        inits = {}
        for slot, dtype in self._locals.items():
            val = self._vt_value(f4 + 6 + 0x18 * (slot - 2), dtype)
            if val != defaults.get(dtype): inits[slot] = val
        return inits

    # ---- v4: structured statements -------------------------------------------------------------
    def _rel(self, pos): return pos - self.stmt_base

    def _is_trailer(self, pos):
        rel = self._rel(pos)
        f0, f1, f2, f3, f4 = (self.u32(pos + 4 * j) for j in range(5))
        return f1 == 0 and f4 == rel + 0x38 and f0 > f3 > f2 > f4

    def _is_block_at(self, pos):
        b = pos + 0x80
        return b + 24 <= len(self.d) and self.u32(b) == 0x02 and self.u32(b + 8) == 0 \
            and self.u32(b + 12) == self._rel(pos) and 0 < self.u32(b + 4) < 1_000_000

    def _seq(self, pos, last, depth, until=None):
        """Statements from pos: until trailer (last None), until absolute position `until`, exactly one (last 0)."""
        out = []
        if until is not None: self._ends.append(until)
        try:
            return self._seq_loop(pos, last, depth, until, out)
        finally:
            if until is not None: self._ends.pop()

    def _seq_loop(self, pos, last, depth, until, out):
        while True:
            if until is not None:
                if pos == until or (pos + 0x80 == until and self._is_block_at(pos)) or self._at(pos) == until: return out, pos
                if pos > until: raise Refused(f"{self._fname}: block end overrun at {pos}")
            elif last is None and self._is_trailer(pos): return out, pos
            begin = pos
            st, pos = self._stmt(pos, depth)
            out.append(st)
            if last == 0: return out, pos
            if last is not None:
                if begin == last or (st[0] in ("DO", "DOTO", "WHILE", "REPEAT") and begin + 0x80 == last): return out, pos
                if begin > last: raise Refused(f"{self._fname}: block end overrun at {begin}")
            if len(out) > 512: raise Refused("statement list too long")

    def _fk(self, frame, slot, why):
        frames = getattr(self, "_frames", None)
        if frames:
            if frame not in frames: raise Refused(why)
            lim = frames[frame][1]
            if slot < 2 or slot > lim + 1: raise Refused(f"{why} (slot {slot} beyond area of {lim} variables)")
            return (frame, slot)
        if frame != getattr(self, "_frame", None): raise Refused(why)
        return slot

    def _new_local(self, key, dtype):
        if isinstance(key, tuple):
            area = self._frames[key[0]][0]
            self._names[key] = f"{'lu' if area == 'u' else 'lv'}{key[1]}"
        else: self._names[key] = f"lv{key}"
        self._locals[key] = dtype

    def _target(self, slot, dtype):
        tname(dtype)
        expected = self._param_types.get(slot, self._locals.get(slot))
        if expected is not None and expected != dtype: raise Refused(f"ASSIGN target type mismatch for slot {slot}")
        if slot not in self._names:
            self._new_local(slot, dtype)
        return self._names[slot]

    def _at(self, pos):
        q = self._inline_assign(pos)
        return pos if q is None else q

    def _inline_assign(self, pos):
        rel, hits = pos - self.stmt_base, []
        for n in range(1, 65):
            q = pos + n * 0x30 + 0x10
            if q + 24 > len(self.d): break
            if self.u32(q) == 0x9C and self.u32(q + 8) == 0 and self.u32(q + 12) == rel and self.u32(q + 20) == n:
                hits.append(q)
        if len(hits) > 1: raise Refused(f"{self._fname}: ambiguous inline ASSIGN table at {pos}")
        return hits[0] if hits else None

    def _kid(self, o, j): return o + self.u16(o + 8 + 2 * j)

    def _stmt(self, pos, depth):
        if hasattr(self, "_statement_offsets"):
            if self._statement_offsets and pos <= self._statement_offsets[-1]: raise Refused(f"statement offsets not strictly increasing at {pos}")
            self._statement_offsets.append(pos)
        if depth > 32: raise Refused("nesting too deep")
        if self._is_block_at(pos): return self._block(pos, depth)
        if pos >= self.stmt_base + 0x80 and self.u32(pos) == 0x02 and self._is_block_at(pos - 0x80):
            return self._block(pos - 0x80, depth)
        inline = self._inline_assign(pos)
        if inline is not None: pos = inline
        full, line, zero = self.u32(pos), self.u32(pos + 4), self.u32(pos + 8)
        op, flags = full & 0xFFFF, full >> 16
        if zero != 0 or line in (0, 0xFFFFFFFF): raise Refused(f"{self._fname}: unsupported statement record {full:#x} at {pos}")
        if full == 0x4F:
            e, w4, kind = self.u32(pos + 12), self.u32(pos + 16), self.u32(pos + 20)
            if w4 == 0xFFFF and kind == 0xE880:
                if getattr(self, "_proc", False):
                    if not e: return ("PRETURN", line, None), pos + 32
                    n = self.pool + e
                    pool_end = min(self.pool + self.sB, len(self.d))
                    if not self.pool <= n or n + 8 > pool_end:
                        raise Refused(f"{self._fname}: return expression node outside pool {n}")
                    node_op = self.u8(n + 2)
                    if node_op == 0x25:
                        if n + 0x20 > pool_end or self.u16(n + 6) != 0x20:
                            raise Refused(f"{self._fname}: return expression node outside pool {n}")
                        if self.u8(n + 19) == 1 and self.u16(n + 22) == 0 and not any(self.bytes_at(n + 24, 8)):
                            return ("PRETURN", line, None), pos + 32
                    return ("PRETURN", line, self.expr(n, self._names)), pos + 32
                return ("RETURN", line, self.expr(self.pool + e, self._names)), pos + 32
            if (w4 & 0xFFFF) == 0xFFFF and (w4 >> 16) >= 1 and e == 0 and kind in (0xE880, 0xE881):
                return self._jump("LEAVE" if kind == 0xE880 else "NEXT", line, w4 >> 16), pos + 32
            raise Refused(f"{self._fname}: unsupported 0x4f variant {w4:#x}/{kind:#x} at {pos}")
        if full in (0x9D, 0x0800009D):
            key = self._fk(self.u16(pos + 24), self.u16(pos + 20), f"{self._fname}: ASSIGN target outside function frame at {pos}")
            tgt = self._target(key, self.u8(pos + 28))
            return ("ASSIGN", line, tgt, self.expr(self.pool + self.u32(pos + 16), self._names)), pos + 56
        if full == 0x9C:
            n, ptr = self.u32(pos + 20), self.u32(pos + 12)
            if not 1 <= n <= 64: raise Refused(f"{self._fname}: ASSIGN pair count {n}")
            base = self.stmt_base + ptr - 4
            pairs = []
            for j in range(n):
                q = base + 0x30 * j
                key = self._fk(self.u16(q + 10), self.u32(q + 12), f"{self._fname}: ASSIGN target outside function frame at {q}")
                pairs.append((self.u32(q), self.u16(q + 8), key))
            items = []
            for (e, dtype, key) in pairs:
                tgt = self._target(key, dtype)
                items.append((tgt, self.expr(self.pool + e, self._names)))
            return ("ASSIGNN", line, items), pos + 48
        if op == 0x9B:
            if flags & ~3: raise Refused(f"{self._fname}: IF flags {flags:#x}")
            cond = self.expr(self.pool + self.u32(pos + 12), self._names)
            t, e = self.u32(pos + 16), self.u32(pos + 20)
            if flags & 1:
                frame = pos + 0x20
                if self.stmt_base + t != frame + 0x80 or not self._is_block_at(frame): raise Refused(f"{self._fname}: THEN block mismatch at {pos}")
                else_begin = None
                if flags & 2: else_begin = self.stmt_base + e - 0x80
                elif e: else_begin = self.stmt_base + e
                then_s, after = self._block(frame, depth + 1, until=else_begin)
            else:
                if self.stmt_base + t not in (pos + 32, self._at(pos + 32)): raise Refused(f"{self._fname}: THEN target is not the next record")
                then_s, after = self._stmt(pos + 32, depth + 1)
                if then_s[0] in ("DO", "DOTO", "WHILE", "REPEAT"): raise Refused("unexpected block as plain THEN")
            else_s = None
            if flags & 2:
                if self.stmt_base + e != after + 0x80 or not self._is_block_at(after): raise Refused(f"{self._fname}: ELSE block mismatch at {pos}")
                else_s, after = self._block(after, depth + 1)
            elif e:
                if self.stmt_base + e not in (after, self._at(after)): raise Refused(f"{self._fname}: ELSE target mismatch at {pos}")
                else_s, after = self._stmt(after, depth + 1)
            return ("IF", line, cond, then_s, else_s), after
        if full == 0x70: return self._case(pos, line, depth)
        if full == 0x2F: return self._run(pos, line)
        if full == APPLY_OPCODE: return self._apply(pos, line)
        raise Refused(f"{self._fname}: unsupported statement record {full:#x} at {pos}")

    def _line_at(self, pos):
        if self._is_block_at(pos): return self.u32(pos + 0x44)
        if pos >= self.stmt_base + 0x80 and self.u32(pos) == 0x02 and self._is_block_at(pos - 0x80): return self.u32(pos - 0x80 + 0x44)
        q = self._inline_assign(pos)
        return self.u32((q if q is not None else pos) + 4)

    def _seq_endline(self, pos, endline, depth):
        if not 0 < endline < 0xFFFFFFFF: raise Refused(f"{self._fname}: block END line {endline}")
        out = []
        while True:
            if self._is_trailer(pos): break
            if self._ends and self._lands(pos, self._ends[-1]): break
            ln = self._line_at(pos)
            if ln > endline: break
            if ln == endline: raise Refused(f"{self._fname}: statement on the END line of a block at {pos}")
            st, pos = self._stmt(pos, depth)
            out.append(st)
            if len(out) > 512: raise Refused("statement list too long")
        return out, pos

    def _lands(self, after, target):
        return target in (after, self._at(after)) or (target == after + 0x80 and self._is_block_at(after))

    def _branch(self, start, sp, boundary, depth):
        if sp == start + 0x80 and self._is_block_at(start):
            return self._block(start, depth + 1, until=boundary)
        if sp not in (start, self._at(start)): raise Refused(f"{self._fname}: CASE branch pointer mismatch at {start}")
        st, after = self._stmt(start, depth + 1)
        if st[0] in ("DO", "DOTO", "WHILE", "REPEAT"): raise Refused(f"{self._fname}: unexpected block in CASE branch at {start}")
        return st, after

    def _case(self, pos, line, depth):
        sel = self.expr(self.pool + self.u32(pos + 12), self._names)
        first, oth, endline = self.u32(pos + 16), self.u32(pos + 20), self.u32(pos + 24)
        if self.u32(pos + 28) != 0 or self.u32(pos + 32) != 0 or endline < line: raise Refused(f"{self._fname}: CASE record shape at {pos}")
        whens, ptr, after, seen = [], first, None, set()
        if first == 0:
            # v12: CASE without WHEN entries (empty, or OTHERWISE-only): a zero word at pos+0x24 stands where the first
            # WHEN entry would start; the next record (OTHERWISE statement/DO frame, or the statement after an empty
            # CASE) starts at pos+0x28.
            # Non-zero word here = exit pointer of a WHEN-less CASE (seen for an empty CASE followed by a statement
            # in the procedure body, synthetic c15); its meaning is not derived in v12 -> explicit refusal.
            if self.u32(pos + 0x24) != 0: raise Refused(f"{self._fname}: CASE without WHEN: exit pointer {self.u32(pos + 0x24):#x} not derived at {pos}")
            after = pos + 0x28
        elif self.stmt_base + first != pos + 0x28:
            raise Refused(f"{self._fname}: CASE first WHEN at {pos}")
        while ptr:
            if ptr in seen or len(whens) >= 256: raise Refused(f"{self._fname}: CASE WHEN chain loop at {pos}")
            seen.add(ptr)
            base = self.stmt_base + ptr - 4
            if after is not None and base + 4 != after: raise Refused(f"{self._fname}: CASE WHEN entry not contiguous at {base}")
            nxt, sp, n, z = (self.u32(base + 4 * j) for j in range(4))
            if z != 0 or not 1 <= n <= 64: raise Refused(f"{self._fname}: CASE WHEN entry at {base}")
            vals = []
            for j in range(n):
                if self.u32(base + 20 + 8 * j) != 0: raise Refused(f"{self._fname}: CASE WHEN value flag at {base}")
                vals.append(self.expr(self.pool + self.u32(base + 16 + 8 * j), self._names))
            start = base + 20 + 8 * n
            if self.u32(base + 16 + 8 * n) != 0 and self._inline_assign(start) is None: raise Refused(f"{self._fname}: CASE WHEN entry tail at {base}")
            boundary = self.stmt_base + nxt if nxt else (self.stmt_base + oth if oth else None)
            st, after = self._branch(start, self.stmt_base + sp, boundary, depth)
            if boundary is not None and not self._lands(after, boundary): raise Refused(f"{self._fname}: CASE branch end mismatch at {start}")
            whens.append((vals, st))
            ptr = nxt
        oth_s = None
        if oth:
            o = self.stmt_base + oth
            start = o - 0x80 if (o == after + 0x80 and self._is_block_at(after)) else after
            oth_s, after = self._branch(start, o, None, depth)
        return ("CASE", line, sel, whens, oth_s), after

    def _jump(self, what, line, target):
        iters = [bid for bid, k in self._stack if k in ("DOTO", "WHILE", "REPEAT")]
        if not iters: raise Refused(f"{self._fname}: {what} outside an iterating block")
        kinds = dict(self._stack)
        if target not in kinds: raise Refused(f"{self._fname}: {what} target block {target} not enclosing")
        if what == "NEXT" and kinds[target] not in ("DOTO", "WHILE", "REPEAT"): raise Refused(f"{self._fname}: NEXT to non-iterating block")
        if target == iters[-1]: return (what, line, None)
        self._labels.add(target)
        return (what, line, f"lb{target}")

    def _block(self, frame, depth, until=None):
        b = frame + 0x80
        line, blast = self.u32(b + 4), self.u32(b + 20)
        if self.u32(frame + 0x60) != 0x80017FFF or self.u32(frame + 0x44) != line:
            raise Refused(f"{self._fname}: block frame signature at {frame}")
        bid = self.u16(frame + 0x5C)
        exit_abs = self.stmt_base + self.u32(frame + 0x7C)
        raw_exit = self.u32(frame + 0x7C)
        use_last = False
        if until is not None: end_abs = until
        elif raw_exit == 0: end_abs, use_last = None, True
        elif exit_abs > b: end_abs = exit_abs
        elif self._ends: end_abs = self._ends[-1]  # exit jumps back (loop continuation): block ends with its parent
        else: raise Refused(f"{self._fname}: block exit points backwards at top level ({frame})")
        p = b + 24
        head, last = ("DO",), blast
        if self.u32(p) == 0x9D and self.u32(p + 56) == 0x0800009D and self.u32(p + 112) == 0x34:
            slot = self.u16(p + 20)
            if self.u16(p + 56 + 20) != slot: raise Refused("loop variable mismatch")
            if self.u16(p + 24) != self.u16(p + 56 + 24): raise Refused("loop variable frame mismatch")
            lkey = self._fk(self.u16(p + 24), slot, "loop variable outside function frame")
            var = self._target(lkey, self.u8(p + 28))
            self._target(lkey, self.u8(p + 56 + 28))
            init, inc, test = self.pool + self.u32(p + 16), self.pool + self.u32(p + 56 + 16), p + 112
            if self.u32(test + 4) != 0xFFFFFFFF or self.u32(test + 8) != 0: raise Refused("loop test record")
            cond = self.pool + self.u32(test + 12)
            if self.u8(inc + 2) != 0x00 or self.u8(inc + 1) != 2 or self.u8(self._kid(inc, 0) + 2) != 0x22 or self.u16(self._kid(inc, 0) + 18) != slot or self.u16(self._kid(inc, 0) + 16) != self.u16(p + 24):
                raise Refused("loop increment shape")
            step = self.expr(self._kid(inc, 1), self._names)
            if self.u8(init + 2) != 0x01 or self.u8(init + 1) != 2 or self.expr(self._kid(init, 1), self._names) != step:
                raise Refused("loop init shape")
            start = self.expr(self._kid(init, 0), self._names)
            want = 0x11 if step.startswith("-") else 0x12
            if self.u8(cond + 2) != want or self.u8(self._kid(cond, 0) + 2) != 0x22 or self.u16(self._kid(cond, 0) + 18) != slot or self.u16(self._kid(cond, 0) + 16) != self.u16(p + 24):
                raise Refused("loop test shape")
            end = self.expr(self._kid(cond, 1), self._names)
            head, last, p = ("DOTO", var, start, end, step), self.u32(test + 20), test + 24
        elif self.u32(p) == 0x34:
            if self.u32(p + 4) != 0xFFFFFFFF or self.u32(p + 8) != 0: raise Refused("while test record")
            head, last, p = ("WHILE", self.expr(self.pool + self.u32(p + 12), self._names)), self.u32(p + 20), p + 24
        h_end, h_err, h_stop, bflags = self.u32(frame + 0x14), self.u32(frame + 0x18), self.u32(frame + 0x24), self.u32(frame + 0x70)
        if h_end or h_err or h_stop:
            if bflags & 0x1 or not bflags & 0x100: raise Refused(f"{self._fname}: block flags {bflags:#x} at {b}")
            want = ((h_err, 0xE865), (h_end, 0xF752), (h_stop, 0xE5F6))
            for j, (ptr, kind) in enumerate(want):
                q = p + 32 * j
                if self.stmt_base + ptr != q: raise Refused(f"{self._fname}: condition handler layout at {b}")
                if (self.u32(q), self.u32(q + 4), self.u32(q + 8), self.u32(q + 12), self.u32(q + 16), self.u32(q + 20), self.u32(q + 24)) != (0x4F, 0xFFFFFFFF, 0, 0, (bid << 16) | bid, kind, 0):
                    raise Refused(f"{self._fname}: non-default condition handler at {q}")
            p += 96
            if self.stmt_base + self.u32(frame + 0x08) != p: raise Refused(f"{self._fname}: REPEAT body start mismatch at {b}")
            head = ("REPEAT",) + head
        else:
            if bflags & 0x101: raise Refused(f"{self._fname}: block flags {bflags:#x} without handlers at {b}")
            if self.u32(p) == 0x4F and self.u32(p + 4) == 0xFFFFFFFF: raise Refused(f"{self._fname}: unexpected condition handler at {b}")
        if until is None and raw_exit == 0 and head[0] != "DO":
            if not self._ends: raise Refused(f"{self._fname}: iterating block without exit at top level ({b})")
            end_abs, use_last = self._ends[-1], False
        self._stack.append((bid, head[0]))
        try:
            if use_last:
                body, after = self._seq_endline(p, self.u32(frame + 0x4C), depth + 1)
            else:
                body, after = self._seq(p, None, depth + 1, until=end_abs)
            if not body: raise Refused(f"{self._fname}: empty block at {b}")
            endline = self.u32(frame + 0x4C)
            if any(not (line <= st[1] <= endline) for st in body): raise Refused(f"{self._fname}: block body outside lines {line}..{endline} at {b}")
        finally:
            self._stack.pop()
        return (head[0], line, head, body, bid), after


def render(fn):
    if fn.get("kind") == "PROCEDURE":
        modes = {1: "INPUT", 2: "OUTPUT", 3: "INPUT-OUTPUT"}
        out = [f"PROCEDURE {fn['name']}:"]
        inits = fn.get("inits", {})
        for p in fn["params"]:
            init = inits.get((p["frame"], p["slot"]))
            out.append(f"  DEFINE {modes[p['mode']]} PARAMETER {p['name']} AS {tname(p['type'])}" + (" NO-UNDO" if p["area"] == "n" else "") + (f" INITIAL {init}" if init is not None else "") + ".")
        for key in sorted(fn["locals"]):
            area = fn["areas"][key]; init = inits.get(key); nm = f"{'lu' if area == 'u' else 'lv'}{key[1]}"
            out.append(f"  DEFINE VARIABLE {nm} AS {tname(fn['locals'][key])}" + (" NO-UNDO" if area == "n" else "") + (f" INITIAL {init}" if init is not None else "") + ".")
        out.extend(_render_body(dict(fn, locals={}, inits={}), procedure=True).splitlines())
        out.append("END PROCEDURE.")
        return "\n".join(out)
    return _render_body(fn)


def _render_body(fn, procedure=False):
    ps = ", ".join(f"INPUT {p['name']} AS {tname(p['type'])}" for p in fn["params"])
    out = [] if procedure else [f"FUNCTION {fn['name']} RETURNS {tname(fn['ret'])} ({ps}):"]
    for slot, t in sorted(fn["locals"].items()):
        init = fn.get("inits", {}).get(slot)
        out.append(f"  DEFINE VARIABLE lv{slot} AS {tname(t)} NO-UNDO" + (f" INITIAL {init}" if init is not None else "") + ".")
    def emit(s, ind):
        pad = "  " * ind
        k = s[0]
        if k == "RETURN": out.append(f"{pad}RETURN {s[2]}.")
        elif k == "RUN": out.append(f"{pad}RUN {s[2]}" + (" (" + ", ".join(f"{m} {t}" for m, t in s[3]) + ")" if s[3] else "") + ".")
        elif k == "PRETURN": out.append(f"{pad}RETURN" + (f" {s[2]}" if s[2] is not None else "") + ".")
        elif k in ("LEAVE", "NEXT"): out.append(f"{pad}{k}" + (f" {s[2]}" if s[2] else "") + ".")
        elif k == "APPLY": out.append(f"{pad}APPLY {s[2]} TO {s[3]}.")
        elif k == "ASSIGN": out.append(f"{pad}{s[2]} = {s[3]}.")
        elif k == "ASSIGNN": out.append(f"{pad}ASSIGN " + " ".join(f"{t} = {e}" for t, e in s[2]) + ".")
        elif k in ("DO", "DOTO", "WHILE", "REPEAT"):
            h = s[2]
            if k == "REPEAT":
                lab = f"lb{s[4]}: " if s[4] in fn.get("labels", set()) else ""
                inner = h[1:]
                if inner[0] == "DO": out.append(f"{pad}{lab}REPEAT:")
                elif inner[0] == "WHILE": out.append(f"{pad}{lab}REPEAT WHILE {inner[1]}:")
                else: out.append(f"{pad}{lab}REPEAT {inner[1]} = {inner[2]} TO {inner[3]}" + ("" if inner[4] == "1" else f" BY {inner[4]}") + ":")
                for x in s[3]: emit(x, ind + 1)
                out.append(f"{pad}END.")
                return
            lab = f"lb{s[4]}: " if s[4] in fn.get("labels", set()) else ""
            if k == "DO": out.append(f"{pad}{lab}DO:")
            elif k == "WHILE": out.append(f"{pad}{lab}DO WHILE {h[1]}:")
            else: out.append(f"{pad}{lab}DO {h[1]} = {h[2]} TO {h[3]}" + ("" if h[4] == "1" else f" BY {h[4]}") + ":")
            for x in s[3]: emit(x, ind + 1)
            out.append(f"{pad}END.")
        elif k == "CASE":
            out.append(f"{pad}CASE {s[2]}:")
            for vals, st in s[3]:
                out.append(f"{pad}  WHEN " + " OR WHEN ".join(vals) + " THEN")
                emit(st, ind + 2)
            if s[4] is not None:
                out.append(f"{pad}  OTHERWISE")
                emit(s[4], ind + 2)
            out.append(f"{pad}END CASE.")
        elif k == "IF":
            out.append(f"{pad}IF {s[2]} THEN")
            emit(s[3], ind + 1)
            if s[4] is not None:
                out.append(f"{pad}ELSE")
                emit(s[4], ind + 1)
        else:
            raise Refused(f"cannot render {k}")
    for st in fn["body"]: emit(st, 1)
    if not procedure: out.append("END FUNCTION.")
    return "\n".join(out)


def decode_functions(data: bytes) -> list[dict]:
    r = RCode(data)
    results = []
    for name, signatures in r.signatures().items():
        result = {"name": name, "block_offset": None, "statement_offsets": []}
        if len(signatures) != 1:
            result.update(status="refused", reason="duplicate signatures")
        else:
            try:
                r._statement_offsets = []
                fn = r.function(name, signatures[0])
                abl = render(fn)
                result.update(status="decoded", abl=abl, block_offset=fn["block"],
                              statement_offsets=r._statement_offsets)
            except Refused as e:
                result.update(status="refused", reason=str(e))
        results.append(result)
    results.sort(key=lambda item: (item["block_offset"] is None, item["block_offset"] or 0))
    return results


def _type_provenance(proc: dict) -> list[dict]:
    """Per-procedure record of type codes whose ABL keyword is not directly recoverable from R-code."""
    codes = {p["type"] for p in proc["params"]} | set(proc["locals"].values())
    out = []
    for code in sorted(codes & HANDLE_TYPE_CODES):
        rendered = TYPES[code]
        if code in HANDLE_CODE_EQUIVALENCE:
            out.append({"code": code, "rendered": rendered, "alternatives": list(HANDLE_CODE_EQUIVALENCE[code][1]),
                        "status": "equivalent", "note": "HANDLE/WIDGET-HANDLE indistinguishable in R-code (OpenEdge 12.2 controlled compilation)"})
        else:
            out.append({"code": code, "rendered": rendered, "alternatives": [], "status": "unique-controlled",
                        "note": "single ABL type for this code in OpenEdge 12.2 controlled compilation"})
    return out


def decode_procedures(data: bytes) -> list[dict]:
    r = RCode(data)
    results = []
    for name, signatures in r.proc_signatures().items():
        item = {"name": name, "block_offset": None, "statement_offsets": []}
        if len(signatures) != 1:
            item.update(status="refused", reason="duplicate signatures")
        else:
            try:
                proc = r.procedure(name, signatures[0])
                item.update(status="decoded", abl=render(proc), block_offset=proc["block"],
                             statement_offsets=proc["statement_offsets"], parameters=proc["params"],
                             run_dependencies=_run_dependencies(proc["body"]))
                provenance = _type_provenance(proc)
                if provenance: item["type_provenance"] = provenance
            except Refused as error:
                item.update(status="refused", reason=str(error))
        results.append(item)
    decoded = {item["name"].casefold() for item in results if item["status"] == "decoded"}
    for item in results:
        if item["status"] != "decoded": continue
        missing = sorted((name for name in item.get("run_dependencies", []) if name.casefold() not in decoded),
                         key=str.casefold)
        if missing: item["missing_dependencies"] = missing
    results.sort(key=lambda item: (item["block_offset"] is None, item["block_offset"] or 0))
    return results


def _run_dependencies(body: list[tuple]) -> list[str]:
    found = set()

    def visit(statement):
        if not isinstance(statement, tuple) or not statement: return
        kind = statement[0]
        if kind == "RUN":
            found.add(statement[2])
        elif kind in ("DO", "DOTO", "WHILE", "REPEAT"):
            for child in statement[3]: visit(child)
        elif kind == "IF":
            visit(statement[3])
            if statement[4] is not None: visit(statement[4])
        elif kind == "CASE":
            for _values, child in statement[3]: visit(child)
            if statement[4] is not None: visit(statement[4])

    for statement in body: visit(statement)
    return sorted(found, key=str.casefold)
