#!/usr/bin/env python3
"""Resolve every XKB layout+variant to 4-level key data via setxkbmap|xkbcomp.
Outputs: <OUT>/index.json  and  <OUT>/kb/<code>.json
Run with -I (isolated) is unnecessary; this reads only system files it is told to."""
import os, re, sys, json, subprocess, xml.etree.ElementTree as ET

OUT = sys.argv[1] if len(sys.argv) > 1 else "/home/ghost/estonian-nodeadkeys/data"
EVDEV = "/usr/share/X11/xkb/rules/evdev.xml"
KEYSYMDEF = "/usr/include/X11/keysymdef.h"

POSITIONS = (
    ["TLDE"] + [f"AE{i:02d}" for i in range(1, 13)] +
    [f"AD{i:02d}" for i in range(1, 13)] +
    [f"AC{i:02d}" for i in range(1, 12)] + ["BKSL"] +
    [f"AB{i:02d}" for i in range(1, 11)] + ["LSGT"]
)
POSSET = set(POSITIONS)

# spacing glyph each dead key stands for (keysymdef has no U+ for dead_*)
DEAD = {
    "dead_grave": "`", "dead_acute": "´", "dead_circumflex": "^",
    "dead_tilde": "~", "dead_macron": "¯", "dead_breve": "˘",
    "dead_abovedot": "˙", "dead_diaeresis": "¨", "dead_abovering": "°",
    "dead_doubleacute": "˝", "dead_caron": "ˇ", "dead_cedilla": "¸",
    "dead_ogonek": "˛", "dead_iota": "ͅ", "dead_voiced_sound": "゛",
    "dead_semivoiced_sound": "゜", "dead_belowdot": "̣", "dead_hook": "˛",
    "dead_horn": "̛", "dead_stroke": "/", "dead_abovecomma": "ʼ",
    "dead_abovereversedcomma": "ʽ", "dead_doublegrave": "̏",
    "dead_belowring": "˳", "dead_belowmacron": "ˍ", "dead_belowcircumflex": "̭",
    "dead_belowtilde": "̰", "dead_belowbreve": "̮", "dead_belowdiaeresis": "̤",
    "dead_invertedbreve": "̑", "dead_belowcomma": "̦", "dead_currency": "¤",
    "dead_greek": "μ", "dead_lowline": "_", "dead_aboveverticalline": "ˈ",
    "dead_belowverticalline": "̩", "dead_longsolidusoverlay": "/",
}

def load_keysyms(path):
    name2char, val2char = {}, {}
    rx = re.compile(r'^#define\s+XK_(\w+)\s+0x([0-9a-fA-F]+)\s*(?:/\*\s*U\+([0-9A-Fa-f]+))?')
    with open(path, encoding="latin-1") as f:
        for line in f:
            m = rx.match(line)
            if not m:
                continue
            name, hexv, u = m.group(1), m.group(2), m.group(3)
            val = int(hexv, 16)
            ch = ""
            if u:
                ch = chr(int(u, 16))
            elif val <= 0xff:
                ch = chr(val)
            if ch:
                name2char.setdefault(name, ch)
                val2char.setdefault(val, ch)
    return name2char, val2char

NAME2CHAR, VAL2CHAR = load_keysyms(KEYSYMDEF)

def tok2char(tok):
    """return (char, is_dead)"""
    t = tok.strip()
    if not t or t in ("NoSymbol", "VoidSymbol", "any"):
        return "", False
    if t in DEAD:
        return DEAD[t], True
    if t.startswith("dead_"):
        return "◌", True  # dotted circle fallback for unmapped dead key
    m = re.fullmatch(r'U([0-9A-Fa-f]{4,6})', t)
    if m:
        try:
            return chr(int(m.group(1), 16)), False
        except ValueError:
            return "", False
    m = re.fullmatch(r'0x([0-9A-Fa-f]+)', t)
    if m:
        v = int(m.group(1), 16)
        if (v & 0xff000000) == 0x01000000:
            try:
                return chr(v & 0x00ffffff), False
            except ValueError:
                return "", False
        if v in VAL2CHAR:
            return VAL2CHAR[v], False
        if v <= 0xff:
            return chr(v), False
        return "", False
    if t in NAME2CHAR:
        return NAME2CHAR[t], False
    return "", False

KEYRX = re.compile(r'key\s+<([A-Z0-9]+)>\s*\{(.*?)\};', re.S)
G1RX = re.compile(r'symbols\[Group1\]\s*=\s*\[([^\]]*)\]')

def resolve(code, variant):
    args = ["setxkbmap", "-layout", code, "-print"]
    if variant:
        args[3:3] = ["-variant", variant]
    try:
        p1 = subprocess.run(args, capture_output=True, timeout=15)
        if p1.returncode != 0 or not p1.stdout:
            return None
        p2 = subprocess.run(["xkbcomp", "-xkb", "-w0", "-", "-"],
                            input=p1.stdout, capture_output=True, timeout=20)
        if not p2.stdout:
            return None
    except (subprocess.TimeoutExpired, OSError):
        return None
    txt = p2.stdout.decode("utf-8", "replace")
    i = txt.find("xkb_symbols")
    if i < 0:
        return None
    txt = txt[i:]
    keys, dead = {}, {}
    for m in KEYRX.finditer(txt):
        pos = m.group(1)
        if pos not in POSSET:
            continue
        g = G1RX.search(m.group(2))
        if not g:
            continue
        toks = g.group(1).split(",")
        lv, dm = [], []
        for tk in toks[:4]:
            ch, isd = tok2char(tk)
            lv.append(ch)
            dm.append("1" if isd else "0")
        while len(lv) < 4:
            lv.append(""); dm.append("0")
        keys[pos] = lv
        if "1" in dm:
            dead[pos] = "".join(dm)
    if not keys:
        return None
    out = {"k": keys}
    if dead:
        out["dead"] = dead
    return out

def main():
    os.makedirs(os.path.join(OUT, "kb"), exist_ok=True)
    tree = ET.parse(EVDEV)
    root = tree.getroot()
    index = []
    total = ok = 0
    for layout in root.findall("./layoutList/layout"):
        ci = layout.find("configItem")
        code = ci.findtext("name")
        if not code:
            continue
        desc = ci.findtext("description") or code
        langs = [l.text for l in ci.findall("languageList/iso639Id") if l.text]
        variants = [("", desc)]
        for v in layout.findall("variantList/variant"):
            vci = v.find("configItem")
            vn = vci.findtext("name")
            if not vn:
                continue
            vd = vci.findtext("description") or f"{desc} ({vn})"
            variants.append((vn, vd))

        vout, vindex = {}, []
        for vn, vd in variants:
            total += 1
            data = resolve(code, vn)
            if data is None:
                continue
            ok += 1
            data["name"] = vd
            vout[vn] = data
            vindex.append({"v": vn, "name": vd})
        if not vout:
            continue
        with open(os.path.join(OUT, "kb", f"{code}.json"), "w", encoding="utf-8") as f:
            json.dump({"code": code, "name": desc, "variants": vout},
                      f, ensure_ascii=False, separators=(",", ":"))
        index.append({"code": code, "name": desc, "langs": langs, "variants": vindex})
        print(f"{code}: {len(vindex)} variants")
    index.sort(key=lambda x: x["name"].lower())
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"layouts": index, "positions": POSITIONS},
                  f, ensure_ascii=False, separators=(",", ":"))
    print(f"\nDONE  layouts={len(index)}  combos ok={ok}/{total}")

if __name__ == "__main__":
    main()
