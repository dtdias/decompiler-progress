"""Porte da regra congelada v3 + checagens de limite para OpenEdge 12.2.

Regra original SHA-256: 5a30919a8633759e36db090b6321e70a366daa6180ff32f7cd693d7ec2710417.

Locators (all structural):
  descriptor table at u32@0x38 + 88 -> A, B offsets/sizes; tail = u32@0x50; k = len - tail
  pool_base = B + k; stmt_base = A + k + 4
  FUNC signature: textual record 'FUNC <name> <x>,<rettype> <x>,<mode> <pname> <ptype> <extent>,...' (NUL-terminated)
  action block: name field align8(len(name)+1)+8, followed by fixed-layout pointers
    to user statements and three system records (0x4f with line 0xffffffff).
  statement list: 0x4f/0x9b are 32 bytes, 0x9c is 48, 0x9d is 56;
    unsupported records refuse the whole function.
"""
import re, struct

RULE_ID = "function-decoder-v3"
RULE_SHA256 = "5a30919a8633759e36db090b6321e70a366daa6180ff32f7cd693d7ec2710417"

TYPES = {1: "CHARACTER", 2: "DATE", 3: "LOGICAL", 4: "INTEGER", 5: "DECIMAL"}
UNARY = {0x7a: "TRIM", 0x2d: "CAPS", 0x2e: "LC", 0x17: "LENGTH", 0x1e: "INTEGER", 0x1f: "STRING"}
NARY = {0x16: ("SUBSTRING", 3), 0x18: ("INDEX", 2), 0xa6: ("REPLACE", 3)}
REVERSED_ARGS = {0xa6}  # REPLACE children are stored in reverse argument order (observed expr-17/expr-17b)


def tname(t):
    if t not in TYPES: raise Refused(f"unsupported data type {t!r}")
    return TYPES[t]
BIN = {0x00: "+", 0x01: "-", 0x02: "*", 0x03: "/", 0x0d: ">", 0x0e: "<", 0x0f: "=", 0x10: "<>", 0x11: ">=", 0x12: "<=", 0x14: "AND", 0x15: "OR"}


RECORD_SIZE = {0x4F: 32, 0x9B: 32, 0x9D: 56, 0x9C: 48}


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
        if depth > 64: raise Refused("expression too deep")
        if not (self.pool <= o < self.pool + self.sB + 65536): raise Refused(f"node outside pool {o}")
        rtype, arity, op = self.u8(o), self.u8(o + 1), self.u8(o + 2)
        if op == 0x25:
            dtype, flags = self.u8(o + 19), self.u16(o + 22)
            size = self.u16(o + 6)
            if dtype == 5:
                if flags == 0x02: return "?"
                sign, nd, scale = self.u8(o + 24), self.u8(o + 25), self.u8(o + 26)
                if sign not in (0, 1) or 27 + nd > size or scale > nd and nd: raise Refused(f"decimal constant at {o}")
                raw_digits = self.bytes_at(o + 27, nd)
                digits = "".join(str(x) for x in raw_digits)
                if any(x > 9 for x in raw_digits): raise Refused(f"decimal digit at {o}")
                if nd == 0: return "0.0"
                ip, fp = (digits[:nd - scale] or "0"), digits[nd - scale:]
                txt = ip + ("." + fp if scale else "")
                return ("-" if sign == 0 else "") + txt
            if flags & 0x02: return "?"
            if dtype == 4: return str(self.i64(o + 24))
            if dtype == 3: return "TRUE" if self.u8(o + 24) else "FALSE"
            raise Refused(f"constant type {dtype:#x}")
        if op == 0xED:
            if arity != 3: raise Refused(f"call arity {arity}")
            size = self.u16(o + 6)
            callee, nargs = self.u32(o + 0x10), self.u32(o + 0x18)
            if callee >= len(self.callees): raise Refused(f"call to unknown function index {callee}")
            args, a = [], o + 0x40
            for j in range(nargs):
                args.append(self.expr(a, names, depth + 1))
                a += self.u16(a + 6)
                if j < nargs - 1:
                    if self.u32(a) != 1: raise Refused(f"call argument mode {self.u32(a)} at {a}")
                    a += 0x20
            if (a if nargs else o + 0x20) != o + size: raise Refused(f"call node size mismatch at {o}")
            return f"{self.callees[callee]}(" + ", ".join(args) + ")"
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
        if op in UNARY and arity == 1: return f"{UNARY[op]}({self.expr(kids[0], names, depth + 1)})"
        if op in NARY and arity == NARY[op][1]:
            ordered = list(reversed(kids)) if op in REVERSED_ARGS else kids
            return NARY[op][0] + "(" + ", ".join(self.expr(x, names, depth + 1) for x in ordered) + ")"
        raise Refused(f"opcode {op:#x}/{arity} at {o}")

    def _is_sys(self, v):
        r = self.stmt_base + v
        return 0 < v and r + 8 <= len(self.d) and self.u32(r) == 0x4F and self.u32(r + 4) == 0xFFFFFFFF

    def block(self, name):
        """Action block with fixed layout: name field align8(len+1)+8 bytes, then user(+4) sys2(+16) sys1(+20) sys3(+32)."""
        key = name.encode("cp850") + b"\x00"
        nf = ((len(key) + 7) // 8) * 8 + 8
        found = []
        for m in re.finditer(re.escape(key), self.bytes_at(self.A, self.sA)):
            b = self.A + m.start()
            if b == 0 or self.u8(b - 1) != 0 or b + nf + 36 > len(self.d): continue
            user, s2, s1, s3 = (self.u32(b + nf + k) for k in (4, 16, 20, 32))
            if s1 < s2 < s3 and all(self._is_sys(v) for v in (s1, s2, s3)) and user > s3:
                found.append((b, user))
        if len(found) != 1: raise Refused(f"action block for {name}: {len(found)} valid candidates")
        return found[0]

    def prepare_callees(self, sigs):
        blocks = []
        for n in sigs:
            try:
                blocks.append((self.block(n)[0], n))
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
        for p in sig["params"]:
            if p["mode"] != 1 or p["extent"] != 0: raise Refused(f"{name}: unsupported parameter {p}")
            tname(p["type"])
        tname(sig["ret"])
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
        pairs = {}
        for (p, op, line) in recs:
            if op == 0x9D:
                targets = [(self.u16(p + 20), self.u8(p + 28))]
            elif op == 0x9C:
                n, ptr = self.u32(p + 20), self.u32(p + 12)
                if not 1 <= n <= 64: raise Refused(f"{name}: ASSIGN pair count {n}")
                base = self.stmt_base + ptr - 4
                pr = []
                for j in range(n):
                    q = base + 0x30 * j
                    if self.u16(q + 10) not in (0, 1): raise Refused(f"{name}: ASSIGN pair flag {self.u16(q + 10)} at {q}")
                    pr.append((self.u32(q), self.u16(q + 8), self.u32(q + 12)))
                pairs[p] = pr
                targets = [(slot, dtype) for (_, dtype, slot) in pr]
            else:
                continue
            for slot, dtype in targets:
                tname(dtype)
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
            elif op == 0x9C:
                body.append(("ASSIGNN", line, [(names[slot], self.expr(self.pool + e, names)) for (e, _, slot) in pairs[p]]))
            else:
                body.append(("ASSIGN", line, names[self.u16(p + 20)], self.expr(self.pool + self.u32(p + 16), names)))
        return {"name": name, "ret": sig["ret"], "params": sig["params"], "locals": locals_, "body": body, "block": blk, "statements": [r[0] for r in recs]}


def render(fn):
    ps = ", ".join(f"INPUT {p['name']} AS {tname(p['type'])}" for p in fn["params"])
    out = [f"FUNCTION {fn['name']} RETURNS {tname(fn['ret'])} ({ps}):"]
    for slot, t in fn["locals"].items():
        out.append(f"  DEFINE VARIABLE lv{slot} AS {tname(t)} NO-UNDO.")
    def text(s):
        if s[0] == "RETURN": return f"RETURN {s[2]}."
        if s[0] == "ASSIGN": return f"{s[2]} = {s[3]}."
        if s[0] == "ASSIGNN": return "ASSIGN " + " ".join(f"{t} = {e}" for t, e in s[2]) + "."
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
    results.sort(key=lambda item: (item["block_offset"] is None, item["block_offset"] or 0))
    return results
