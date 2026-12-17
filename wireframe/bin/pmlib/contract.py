"""The interface contract (pm/contracts/interface.json): the one thing the members share. Checks, versioned install, summary."""
import hashlib
import json
import os

from roomlib import jsonio

from . import schema, store

EDGES = ("left", "right", "top", "bottom")


def contracts_dir(root):
    return os.path.join(store.pm_dir(root), "contracts")


def contract_path(root):
    return os.path.join(contracts_dir(root), "interface.json")


def read_file(path):
    """(document, errors): the parsed JSON file, or why it cannot be read."""
    try:
        with open(path, "rb") as f:
            return jsonio.loads(f.read()), []
    except OSError as e:
        return None, ["cannot read %s: %s" % (path, e.strerror or e)]
    except jsonio.Hostile as e:
        return None, ["%s is not JSON: %s" % (path, e)]


def bbox(outline):
    """(x0, y0, x1, y1) of the outline, or None when it lacks what its kind needs."""
    if outline.get("kind") == "rect":
        w, h = outline.get("w"), outline.get("h")
        return (0.0, 0.0, float(w), float(h)) if w is not None and h is not None else None
    pts = outline.get("points")
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _dups(items, key, label):
    seen, out = set(), []
    for it in items:
        if it[key] in seen:
            out.append("%s %s appears more than once" % (label, it[key]))
        seen.add(it[key])
    return out


def problems(doc):
    """What is wrong with an interface document, one sentence each: the schema first, then the sanity rules."""
    errs = schema.validate(doc, store.schema_of("interface"))
    if errs:
        return errs
    out = []
    o = doc["board"]["outline"]
    if o["kind"] == "rect" and ("w" not in o or "h" not in o or "points" in o):
        return ["board.outline: a rect has w and h and no points"]
    if o["kind"] == "polygon" and ("points" not in o or "w" in o or "h" in o):
        return ["board.outline: a polygon has points and no w or h"]
    x0, y0, x1, y1 = bbox(o)

    def inside(x, y, w=0.0, h=0.0):
        return x0 <= x and y0 <= y and x + w <= x1 and y + h <= y1

    out += _dups(doc["holes"], "id", "hole") + _dups(doc["keepouts"], "id", "keep-out")
    out += _dups(doc["fixed_parts"], "ref", "fixed part") + _dups(doc["connectors"], "ref", "connector")
    for h in doc["holes"]:
        r = h["d"] / 2.0
        if not (x0 <= h["x"] - r and y0 <= h["y"] - r and h["x"] + r <= x1 and h["y"] + r <= y1):
            out.append("hole %s at (%g, %g) d %g is not inside the outline's box (%g..%g, %g..%g)" % (h["id"], h["x"], h["y"], h["d"], x0, x1, y0, y1))
    for k in doc["keepouts"]:
        if not inside(k["x"], k["y"], k["w"], k["h"]):
            out.append("keep-out %s (%g, %g, %g x %g) is not inside the outline's box (%g..%g, %g..%g)" % (k["id"], k["x"], k["y"], k["w"], k["h"], x0, x1, y0, y1))
    parts = {p["ref"] for p in doc["fixed_parts"]}
    for p in doc["fixed_parts"]:
        if not inside(p["x"], p["y"]):
            out.append("fixed part %s at (%g, %g) is not inside the outline's box (%g..%g, %g..%g)" % (p["ref"], p["x"], p["y"], x0, x1, y0, y1))
    for c in doc["connectors"]:
        length = (y1 - y0) if c["edge"] in ("left", "right") else (x1 - x0)
        if c["offset"] > length:
            out.append("connector %s offset %g is past the %s edge (length %g)" % (c["ref"], c["offset"], c["edge"], length))
        if c["ref"] not in parts:
            out.append("connector %s is not a fixed part: add it to fixed_parts" % c["ref"])
    return out


def sha256_of(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def installed(root):
    """The installed contract document, or None."""
    p = contract_path(root)
    if not os.path.isfile(p):
        return None
    doc, errs = read_file(p)
    if errs:
        raise store.StoreError("contracts/interface.json: " + "; ".join(errs))
    return doc


def install(root, doc):
    """Write `doc` as version installed + 1 (the old file is kept as interface.v<N>.json). Returns (version, sha256). Under the lock."""
    old = installed(root)
    v_old = old["version"] if old and isinstance(old.get("version"), int) else 0
    if old is not None:
        store.atomic_write(os.path.join(contracts_dir(root), "interface.v%d.json" % v_old), json.dumps(old, ensure_ascii=False, indent=2) + "\n")
    version = v_old + 1
    doc = dict(doc, version=version)
    errs = problems(doc)
    if errs:
        raise store.StoreError("interface.json would be invalid: " + "; ".join(errs[:3]))
    text = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    store.atomic_write(contract_path(root), text)
    return version, hashlib.sha256(text.encode("utf-8")).hexdigest()


def show_lines(doc, sha):
    """A summary of at most 15 lines."""
    o = doc["board"]["outline"]
    box = bbox(o)
    size = "%g x %g mm" % (o["w"], o["h"]) if o["kind"] == "rect" else "polygon, %d points, box %g x %g mm" % (len(o["points"]), box[2] - box[0], box[3] - box[1])
    own = doc["owners"]
    out = ["interface contract v%d (sha256 %s), mm" % (doc["version"], sha[:12]),
           "board: %s, %g mm thick, origin %s (outline owner %s)" % (size, doc["board"]["thickness"], doc["board"]["origin"], own["outline"]),
           "heights: top %g, bottom %g mm (owner %s)" % (doc["heights"]["top_max"], doc["heights"]["bottom_max"], own["heights"]),
           "holes (%s): %s" % (own["holes"], ", ".join("%s d%g%s" % (h["id"], h["d"], " plated" if h["plated"] else "") for h in doc["holes"][:8]) or "none"),
           "keep-outs (%s): %s" % (own["keepouts"], ", ".join("%s %s %g x %g" % (k["id"], k["side"], k["w"], k["h"]) for k in doc["keepouts"][:8]) or "none"),
           "fixed parts (%s): %s" % (own["fixed_parts"], ", ".join("%s %s" % (p["ref"], p["what"]) for p in doc["fixed_parts"][:8]) or "none"),
           "connectors (%s): %s" % (own["connectors"], ", ".join("%s %s +%g" % (c["ref"], c["edge"], c["offset"]) for c in doc["connectors"][:8]) or "none")]
    if doc["notes"]:
        out.append("notes: %s" % doc["notes"][:200])
    return out[:15]
