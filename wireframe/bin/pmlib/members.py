"""The member manifests (members/<id>.json): the one source for a member's tools, limits, trust and estimate defaults.
Loaded and checked once; a bad manifest is an error that names its file."""
import json
import os
import re

from roomlib import jsonio

from . import schema, store

MEMBERS_DIR = os.path.join(store.PLUGIN, "members")
_cache = {}


class MemberError(Exception):
    """A manifest that cannot be read or does not fit members/member.schema.json."""


def _problems(m):
    """What is wrong with a manifest beyond its schema (each message names the field)."""
    errs = []
    if m["server"] != m["id"]:
        errs.append("server: must equal id (%s)" % m["id"])
    if m["trust"] == "probation" and not m["probation"]:
        errs.append("probation: a probation member needs {suite_threshold, clean_jobs}")
    if m["status"] == "available" and not m["dispatch"]:
        errs.append("dispatch: an available member needs at least one dispatch tool")
    for i, p in enumerate(m["after_g3"]["patterns"]):
        try:
            re.compile(p)
        except re.error as e:
            errs.append("after_g3.patterns[%d]: %s" % (i, e))
    return errs


def load_file(path):
    """One manifest, checked. MemberError names the file."""
    name = os.path.basename(path)
    try:
        with open(path, "rb") as f:
            m = jsonio.loads(f.read())
    except (OSError, jsonio.Hostile) as e:
        raise MemberError("%s: cannot read: %s" % (name, e))
    errs = schema.validate(m, store.schema_of("member"))
    if not errs:
        errs = _problems(m)
    if not errs and name != m["id"] + ".json":
        errs = ["id: %s does not match the file name" % m["id"]]
    if errs:
        raise MemberError("%s: %s" % (name, "; ".join(errs[:3])))
    return m


def load_dir(d):
    """{id: manifest} for every members/*.json in `d`; MemberError at the first bad file."""
    out = {}
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    except OSError as e:
        raise MemberError("members folder %s: %s" % (d, e))
    for n in names:
        m = load_file(os.path.join(d, n))
        out[m["id"]] = m
    return out


def problems_in(d=None):
    """[message] for each manifest in `d` that fails; [] when all are sound (used by pm doctor)."""
    d = d or MEMBERS_DIR
    out = []
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    except OSError as e:
        return ["members folder %s: %s" % (d, e)]
    for n in names:
        try:
            load_file(os.path.join(d, n))
        except MemberError as e:
            out.append(str(e))
    return out


def all_members():
    """{id: manifest} of the plugin's members/, loaded once."""
    if "all" not in _cache:
        _cache["all"] = load_dir(MEMBERS_DIR)
    return _cache["all"]


def get(member):
    """The manifest of `member`, or None when there is none."""
    return all_members().get(member)


def ids():
    return tuple(sorted(all_members()))


def available():
    """The ids of the members that can take a job now."""
    return tuple(i for i, m in sorted(all_members().items()) if m["status"] == "available")


def planned(server):
    """True when `server` is a member that is only planned."""
    m = next((m for m in all_members().values() if m["server"] == server), None)
    return bool(m) and m["status"] == "planned"


def by_server(server):
    return next((m for m in all_members().values() if m["server"] == server), None)


def is_dispatch(member, tool):
    m = get(member)
    return bool(m) and any(d["tool"] == tool for d in m["dispatch"])


def is_poll(member, tool, args):
    """A poll: one of the member's poll tools, or a dispatch tool called with a `job` argument."""
    m = get(member)
    if not m:
        return False
    return tool in m["poll"]["tools"] or (tool in m["poll"]["dispatch_with_job_arg"] and isinstance(args, dict) and args.get("job") is not None)


def is_read(member, tool):
    """A tool the PM may call at any time: the member's reads, its verify tools and its poll tools."""
    m = get(member)
    return bool(m) and (tool in m["reads"] or tool in m["poll"]["tools"] or any(v["tool"] == tool for v in m["verify"]))


def after_g3(member, tool):
    """True when `tool` is one the PM may call only after G3 (the member's after_g3 tools and patterns)."""
    m = get(member)
    return bool(m) and (tool in m["after_g3"]["tools"] or any(re.match(p, tool) for p in m["after_g3"]["patterns"]))


def defaults(member):
    """(per_attempt {unit: [O, M, P]}, source_note) for a member with estimate defaults, else None."""
    m = get(member)
    d = m and m["estimate_defaults"]
    return ({u: list(v) for u, v in d["per_attempt"].items()}, d["source_note"]) if d else None


def jobs_at_once(member):
    m = get(member)
    return m["limits"]["jobs_at_once"] if m else 1
