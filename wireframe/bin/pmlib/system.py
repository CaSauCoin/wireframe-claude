"""System maps: pm/concept/<Cn>.system.json (a typed source), its validator and the Mermaid render into <Cn>.md."""
import os
import re

from roomlib import jsonio

from . import schema, store

BEGIN, END = "<!-- system:begin -->", "<!-- system:end -->"
DOMAINS = ("electronics", "mechanics", "firmware", "outside")
_ESC = (("#", "#35;"), ("&", "#38;"), ('"', "#34;"), ("[", "#91;"), ("]", "#93;"), ("|", "#124;"), ("`", "#96;"), ("<", "#60;"), (">", "#62;"),
        ("\r", " "), ("\n", " "), ("\t", " "))


def path_of(root, cn, ext):
    return os.path.join(store.pm_dir(root), "concept", "%s.%s" % (cn, ext))


def load(root, cn):
    """(data, problems): the JSON file, or None with what is wrong with it."""
    p = path_of(root, cn, "system.json")
    try:
        with open(p, "rb") as f:
            data = jsonio.loads(f.read())
    except OSError:
        return None, ["pm/concept/%s.system.json does not exist" % cn]
    except jsonio.Hostile as e:
        return None, ["pm/concept/%s.system.json cannot be read: %s" % (cn, e)]
    errs = schema.validate(data, store.schema_of("system"))
    if errs:
        return None, errs[:8]
    out = []
    if data["concept"] != cn:
        out.append("concept is %s, but the file is %s's" % (data["concept"], cn))
    ids = [b["id"] for b in data["blocks"]]
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        out.append("block id %s is used more than once" % i)
    known, linked = set(ids), set()
    for k, l in enumerate(data["links"]):
        for end in ("from", "to"):
            if l[end] not in known:
                out.append("link %d: %s %s is not a block" % (k + 1, end, l[end]))
        if l["from"] == l["to"]:
            out.append("link %d: %s links to itself" % (k + 1, l["from"]))
        linked.update((l["from"], l["to"]))
    for b in data["blocks"]:
        if b["id"] not in linked:
            out.append("block %s is in no link" % b["id"])
    return (None if out else data), out


def esc(text):
    for a, b in _ESC:
        text = text.replace(a, b)
    return text


def mermaid(data):
    lines = ["flowchart LR"]
    for d in DOMAINS:
        blocks = [b for b in data["blocks"] if b["domain"] == d]
        if not blocks:
            continue
        lines.append('  subgraph d_%s["%s"]' % (d, d))
        lines += ['    b_%s["%s"]' % (b["id"], esc(b["label"])) for b in blocks]
        lines.append("  end")
    for l in data["links"]:
        label = l["kind"] + (": " + l["label"] if l.get("label") else "")
        lines.append('  b_%s -->|"%s"| b_%s' % (l["from"], esc(label), l["to"]))
    return "\n".join(lines)


def splice(text, begin, end, body):
    """`text` with the lines between the marker lines replaced by `body`; None when the markers are not there once each, in order."""
    lines = text.split("\n")
    b = [i for i, l in enumerate(lines) if l.strip() == begin]
    e = [i for i, l in enumerate(lines) if l.strip() == end]
    if len(b) != 1 or len(e) != 1 or b[0] > e[0]:
        return None
    return "\n".join(lines[:b[0] + 1] + body.split("\n") + lines[e[0]:])


def render(root, cn, data):
    """Write the diagram into pm/concept/<Cn>.md. Returns None, or what is wrong."""
    p = path_of(root, cn, "md")
    try:
        with open(p, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return "pm/concept/%s.md does not exist: write it from the concept template first" % cn
    new = splice(text, BEGIN, END, "```mermaid\n" + mermaid(data) + "\n```")
    if new is None:
        return "pm/concept/%s.md lacks the lines %s and %s (once each, in that order)" % (cn, BEGIN, END)
    store.atomic_write(p, new)
    return None
