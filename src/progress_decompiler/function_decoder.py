"""Porte da regra congelada v2 + checagens de limite (sem mudança semântica para entradas válidas).

Regra original SHA-256: 43abf5db801de30da7553a8bb42ea10f0f7d49b73af28d2cce968081572027f9.

Locators (all structural):
  descriptor table at u32@0x38 + 88 -> A, B offsets/sizes; tail = u32@0x50; k = len - tail
  pool_base = B + k; stmt_base = A + k + 4
  FUNC signature: textual record 'FUNC <name> <x>,<rettype> <x>,<mode> <pname> <ptype> <extent>,...' (NUL-terminated)
  action block: unique occurrence of b'<name>\\0' inside region A; fields after it hold pointers (rel. stmt_base)
    sys1, sys2, sys3 to three system records (0x4f with line 0xffffffff); user_start = u32 at (field_of_sys2 - 12)
  statement list: contiguous 32-byte records from stmt_base+user_start to trailer E, where the trailer at E holds
    u32 E+0x60, 0, E+0x50, E+0x58, E+0x38 (rel. stmt_base). Any record that is not exactly opcode 0x4f/0x9b/0x9d
    -> the whole function is refused.
"""
import re, struct

RULE_ID = "function-decoder-v2"
RULE_SHA256 = "43abf5db801de30da7553a8bb42ea10f0f7d49b73af28d2cce968081572027f9"

TYPES = {1: "CHARACTER", 3: "LOGICAL", 4: "INTEGER", 5: "DECIMAL"}
BIN = {0x00: "+", 0x01: "-", 0x02: "*", 0x03: "/", 0x0d: ">", 0x0e: "<", 0x0f: "=", 0x10: "<>", 0x11: ">=", 0x12: "<=", 0x14: "AND", 0x15: "OR"}


RECORD_SIZE = {0x4F: 32, 0x9B: 32, 0x9D: 56}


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
            for p in parts[2:] if len(parts) > 2 else []:
                f = p.split()
                if len(f) != 4: raise Refused(f"param spec {p!r}")
                params.append({"mode": int(f[0]), "name": f[1], "type": int(f[2]), "extent": int(f[3])})
            # parts[1] = '<x> <mode?>' first param mode is merged with second field; re-parse robustly
            out.setdefault(name, []).append({"ret": ret, "raw": m.group(2).decode("cp850"), "params": params})
        return out

    def expr(self, o, names, depth=0):
        if depth > 64: raise Refused("expression too deep")
        if not (self.pool <= o < self.pool + self.sB + 65536): raise Refused(f"node outside pool {o}")
        rtype, arity, op = self.u8(o), self.u8(o + 1), self.u8(o + 2)
        if op == 0x25:
            dtype, flags = self.u8(o + 19), self.u16(o + 22)
            if flags & 0x02: return "?"
            if dtype == 4: return str(self.i64(o + 24))
            if dtype == 3: return "TRUE" if self.u8(o + 24) else "FALSE"
            raise Refused(f"constant type {dtype:#x}")
        if op == 0x98:
            s = self.txs + self.u32(o + 16)
            return '"' + self.bytes_at(s, self.u32(o + 20)).decode("cp850").replace('"', '""') + '"'
        if op == 0x22:
            slot = self.u16(o + 18)
            if slot not in names: raise Refused(f"unresolved slot {slot}")
            return names[slot]
        kids = [o + self.u16(o + 8 + 2 * j) for j in range(arity)]
        if op in BIN and arity == 2:
            a, b = (self.expr(x, names, depth + 1) for x in kids)
            return f"({a} {BIN[op]} {b})"
        if op == 0x13 and arity == 1: return f"NOT {self.expr(kids[0], names, depth + 1)}"
        if op == 0x7a and arity == 1: return f"TRIM({self.expr(kids[0], names, depth + 1)})"
        if op == 0x16 and arity == 3: return "SUBSTRING(" + ", ".join(self.expr(x, names, depth + 1) for x in kids) + ")"
        raise Refused(f"opcode {op:#x}/{arity} at {o}")

    def function(self, name, sig):
        key = name.encode("cp850") + b"\x00"
        hits = [m.start() for m in re.finditer(re.escape(key), self.bytes_at(self.A, self.sA))]
        hits = [h + self.A for h in hits if self.u8(self.A + h - 1) == 0]
        if len(hits) != 1: raise Refused(f"action block for {name}: {len(hits)} candidates")
        blk = hits[0]
        # find sys pointers: scan fields after name for three u32 that point to system records
        sys_fields = []
        for f in range(blk, blk + 96, 1):
            v = self.u32(f)
            r = self.stmt_base + v
            if 0 < v < self.sA + 65536 and r + 8 <= len(self.d) and self.u32(r) == 0x4F and self.u32(r + 4) == 0xFFFFFFFF:
                sys_fields.append((f, v))
        if len(sys_fields) != 3: raise Refused(f"system pointers for {name}: {len(sys_fields)}")
        sys_sorted = sorted(v for _, v in sys_fields)
        f_sys2 = [f for f, v in sys_fields if v == sys_sorted[1]][0]
        user = self.u32(f_sys2 - 12)
        names = {2 + i: p["name"] for i, p in enumerate(sig["params"])}
        recs, pos = [], self.stmt_base + user
        while True:
            rel = pos - self.stmt_base
            f0, f1, f2, f3, f4 = (self.u32(pos + 4 * j) for j in range(5))
            if f1 == 0 and f4 == rel + 0x38 and f0 > f3 > f2 > f4:
                break
            op, line, zero = f0, f1, f2
            if op not in RECORD_SIZE or zero != 0 or line in (0, 0xFFFFFFFF):
                raise Refused(f"{name}: unsupported statement record {op:#x} at {pos}")
            recs.append((pos, op, line))
            pos += RECORD_SIZE[op]
            if len(recs) > 256: raise Refused("statement list too long")
        if not recs or recs[-1][1] != 0x4F: raise Refused(f"{name}: does not end with RETURN")
        nxt = {recs[j][0]: recs[j + 1][0] for j in range(len(recs) - 1)}
        body, locals_ = [], {}
        for (p, op, line) in recs:
            if op == 0x9D:
                slot, dtype = self.u16(p + 20), self.u8(p + 28)
                if slot not in names:
                    names[slot] = f"lv{slot}"
                    locals_[slot] = dtype
        for (p, op, line) in recs:
            if op == 0x4F:
                body.append(("RETURN", line, self.expr(self.pool + self.u32(p + 12), names)))
            elif op == 0x9B:
                then_t, else_t = self.stmt_base + self.u32(p + 16), self.u32(p + 20)
                if then_t != nxt.get(p): raise Refused(f"{name}: THEN target is not the next record")
                if else_t and self.stmt_base + else_t != nxt.get(nxt.get(p)): raise Refused(f"{name}: ELSE target is not the record after THEN")
                body.append(("IF", line, self.expr(self.pool + self.u32(p + 12), names), bool(else_t)))
            else:
                body.append(("ASSIGN", line, names[self.u16(p + 20)], self.expr(self.pool + self.u32(p + 16), names)))
        return {"name": name, "ret": sig["ret"], "params": sig["params"], "locals": locals_, "body": body, "block": blk, "statements": [r[0] for r in recs]}


def render(fn):
    ps = ", ".join(f"INPUT {p['name']} AS {TYPES.get(p['type'], '?')}" for p in fn["params"])
    out = [f"FUNCTION {fn['name']} RETURNS {TYPES.get(fn['ret'], '?')} ({ps}):"]
    for slot, t in fn["locals"].items():
        out.append(f"  DEFINE VARIABLE lv{slot} AS {TYPES.get(t, '?')} NO-UNDO.")
    def text(s):
        if s[0] == "RETURN": return f"RETURN {s[2]}."
        if s[0] == "ASSIGN": return f"{s[2]} = {s[3]}."
        raise Refused("nested IF not supported")
    i, b = 0, fn["body"]
    while i < len(b):
        s = b[i]
        if s[0] == "IF":
            line = f"  IF {s[2]} THEN {text(b[i + 1])}"
            if s[3]:
                line += f" ELSE {text(b[i + 2])}"
                i += 1
            out.append(line); i += 2
        else:
            out.append("  " + text(s)); i += 1
    out.append("END FUNCTION.")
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
                fn = r.function(name, signatures[0])
                abl = render(fn)
                result.update(status="decoded", abl=abl, block_offset=fn["block"],
                              statement_offsets=fn["statements"])
            except Refused as e:
                result.update(status="refused", reason=str(e))
        results.append(result)
    return results
