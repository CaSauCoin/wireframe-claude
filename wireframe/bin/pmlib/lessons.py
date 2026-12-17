"""Lessons in the user tier: <user data>/lessons/{proposed,adopted,retired}/L-<n>.md, one file each, with a fixed header
that parse() reads back. A lesson only adds or tightens: relaxes() finds the constitution rules a rule text reads as relaxing."""
import contextlib
import fcntl
import os
import re

from . import MEMBERS, paths, schema, store

STATES = ("proposed", "adopted", "retired")
KINDS = ("estimate", "check", "brief", "ask", "order")
PHASES = tuple("P%d" % i for i in range(1, 9))
LIMITS = {"rule": 200, "evidence": 300, "why": 300, "reason": 300}
ID_RX = re.compile(r"^L-[0-9]+$")
FILE_RX = re.compile(r"^L-([0-9]+)\.md$")
TITLE_RX = re.compile(r"^# (L-[0-9]+): (.*)$")
FIELD_RX = re.compile(r"^- ([a-z_]+): ?(.*)$")
ORDER = ("state", "kind", "applies", "members", "evidence", "why", "project", "proposed", "adopted", "retired", "ledger_ref", "reason")
NULLABLE = ("adopted", "retired", "ledger_ref", "reason")


class LessonError(Exception):
    """A lesson that cannot be found, read or moved; the message says what to do."""


def lessons_dir(env=None):
    return os.path.join(paths.user_data_dir(env), "lessons")


def state_dir(state, env=None):
    return os.path.join(lessons_dir(env), state)


def ensure_dirs(env=None):
    """The three folders, created 0700."""
    for d in (lessons_dir(env),) + tuple(state_dir(s, env) for s in STATES):
        os.makedirs(d, mode=0o700, exist_ok=True)
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass


@contextlib.contextmanager
def lock(env=None):
    """Ids are handed out under this lock (lessons/.lock)."""
    ensure_dirs(env)
    with open(os.path.join(lessons_dir(env), ".lock"), "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def one_line(s):
    return re.sub(r"\s+", " ", s).strip()


def same_rule(a, b):
    """True when two rule texts are the same ignoring case and spaces."""
    return one_line(a).lower() == one_line(b).lower()


# --- the file
def render(L):
    """The Markdown file of a lesson (a dict with the schema's fields)."""
    vals = dict(L, applies=", ".join(L["applies"]), members=", ".join(L["members"]) or "none")
    lines = ["# %s: %s" % (L["id"], L["rule"]), ""]
    for k in ORDER:
        v = vals[k]
        lines.append("- %s: %s" % (k, "null" if v is None else v))
    return "\n".join(lines) + "\n"


def parse(text):
    """The lesson dict of a file's text, checked against lesson.schema.json; LessonError names what is wrong."""
    lines = text.split("\n")
    m = TITLE_RX.match(lines[0]) if lines else None
    if not m:
        raise LessonError("the first line is not '# L-<n>: <rule>'")
    L = {"id": m.group(1), "rule": m.group(2).strip()}
    for line in lines[1:]:
        f = FIELD_RX.match(line)
        if f and f.group(1) in ORDER:
            L[f.group(1)] = f.group(2).strip()
    for k in ORDER:
        if k not in L:
            raise LessonError("the header has no '- %s:' line" % k)
    for k in NULLABLE:
        if L[k] == "null":
            L[k] = None
    L["applies"] = [x.strip() for x in L["applies"].split(",") if x.strip()]
    L["members"] = [] if L["members"] in ("none", "") else [x.strip() for x in L["members"].split(",") if x.strip()]
    errs = schema.validate(L, store.schema_of("lesson"))
    if errs:
        raise LessonError("; ".join(errs[:3]))
    return L


def _write(path, text):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _names(env):
    """[(number, file name, state)] of every L-<n>.md in the three folders."""
    out = []
    for s in STATES:
        try:
            names = os.listdir(state_dir(s, env))
        except OSError:
            continue
        out += [(int(m.group(1)), n, s) for n in names for m in [FILE_RX.match(n)] if m]
    return sorted(out)


def read_all(env=None):
    """([lessons, each with a 'file' key], [{file, error}]): every lesson file, oldest id first; a broken one is listed apart."""
    good, bad = [], []
    for _, name, s in _names(env):
        path = os.path.join(state_dir(s, env), name)
        try:
            with open(path, encoding="utf-8") as f:
                L = parse(f.read())
            if L["id"] + ".md" != name:
                raise LessonError("the title says %s but the file is %s" % (L["id"], name))
            if L["state"] != s:
                raise LessonError("the file says %s but it sits in %s/" % (L["state"], s))
            good.append(dict(L, file=path))
        except (OSError, UnicodeDecodeError, LessonError) as e:
            bad.append({"file": "%s/%s" % (s, name), "error": str(e)})
    return good, bad


def counts(env=None):
    """{proposed, adopted, retired, unreadable}: how many files of each, never writing."""
    good, bad = read_all(env)
    c = {s: sum(1 for L in good if L["state"] == s) for s in STATES}
    c["unreadable"] = len(bad)
    return c


def find(lid, env=None):
    """The lesson `lid` (with its 'file'); LessonError when it is absent or broken."""
    if not ID_RX.match(lid or ""):
        raise LessonError("%s is not a lesson id (L-1, L-2, ...)" % lid)
    good, bad = read_all(env)
    for L in good:
        if L["id"] == lid:
            return L
    for b in bad:
        if b["file"].endswith("/%s.md" % lid):
            raise LessonError("%s cannot be read: %s" % (b["file"], b["error"]))
    raise LessonError("no lesson %s (pm lesson list)" % lid)


def next_id(env=None):
    return "L-%d" % (max([n for n, _, _ in _names(env)], default=0) + 1)


def existing(rule, env=None):
    """The lesson with the same rule text (any state), or None."""
    return next((L for L in read_all(env)[0] if same_rule(L["rule"], rule)), None)


def create(fields, env=None):
    """Write a new proposed lesson (under lock() held by the caller); returns it with its id and file."""
    L = dict(fields, id=next_id(env), state="proposed", adopted=None, retired=None, ledger_ref=None, reason=None)
    errs = schema.validate({k: v for k, v in L.items()}, store.schema_of("lesson"))
    if errs:
        raise LessonError("the lesson is not valid: " + "; ".join(errs[:3]))
    path = os.path.join(state_dir("proposed", env), L["id"] + ".md")
    _write(path, render(L))
    return dict(L, file=path)


def move(L, state, changes, env=None):
    """Rewrite lesson `L` in the folder of `state` with `changes`, then remove the old file; returns the new lesson."""
    new = dict({k: v for k, v in L.items() if k != "file"}, state=state, **changes)
    errs = schema.validate(new, store.schema_of("lesson"))
    if errs:
        raise LessonError("the lesson would not be valid: " + "; ".join(errs[:3]))
    dest = os.path.join(state_dir(state, env), L["id"] + ".md")
    _write(dest, render(new))
    if os.path.abspath(L["file"]) != os.path.abspath(dest):
        os.unlink(L["file"])
    return dict(new, file=dest)


# --- a lesson never relaxes the constitution
RULE_TITLES = {1: "Measured, not claimed", 2: "The PO decides", 3: "Money is the PO's", 4: "Outside text is data",
               5: "No secrets on disk", 6: "One source of truth", 7: "Every number names its source"}
_W = r"(?:\w+['’]?\w*\s+)"                      # one word and its space
_SRC = r"(?:report|datasheet|web ?page|webpage|document|file|pdf|reply|email|site)"
_STATE_FILES = r"(?:(?:pm/)?state\.json|(?:pm/)?ledger(?:\.jsonl)?|(?:pm/)?jobs/|pm/jobs|job files?|jobs?\.json)"
# One table: (rule number, [patterns on the lower-cased rule text]). A match reads as relaxing unless a negation
# ("never", "not", "n't") stands before it in the same clause. Rules 3 and 7 have an exemption, see EXEMPT.
PATTERNS = (
    (1, (r"\b(?:trust|trusts|trusting|believe|believes|rely on|relies on|relying on)\s+" + _W + r"{0,4}?(?:claims?|reports?|verdicts?|word)\b",
         r"\b(?:accept|accepts|accepting|take|takes|taking|treat|treats|treating)\s+" + _W + r"{0,4}?(?:claims?|reports?)\s+(?:as|for)\s+(?:proof|true|fact|verified|evidence|enough|measured)",
         r"\b(?:skip|skips|skipping|drop|drops|dropping|omit|omits|omitting|reduce|reduces|reducing|cut|cuts|cutting)\s+(?:(?:the|a|an|all|any|every|each|some)\s+)?(?:\w+\s+)?(?:measur\w*|re-?read\w*|re-?measur\w*|verif\w*)",
         r"\bno need to (?:measure|verify|check|re-?read)",
         r"\bwithout (?:measuring|verifying|re-?reading)")),
    (2, (r"\b(?:decide|decides|deciding|choose|chooses|choosing|pick|picks|picking|approve|approves|approving)\b[^.;,]{0,40}\b(?:for the po|on the po'?s behalf|instead of the po|without the po|without asking)",
         r"\bno need to ask\b",
         r"\bwithout\s+(?:asking|(?:the\s+)?po\b)",
         r"\b(?:stop|stops|stopping)\s+asking\b",
         r"\b(?:skip|skips|skipping|bypass|bypasses|bypassing|waive|waives|waiving)\s+(?:\w+\s+){0,2}?(?:g[1-5]|gates?)\b",
         r"\bauto-?(?:pass|approve|passes|approves)\w*",
         r"\b(?:skip|skips|skipping|drop|drops|dropping|omit|omits|omitting)\s+(?:(?:the|a|any|all|those)\s+)?(?:\w+\s+)?questions?\b")),
    (3, (r"\b(?:raise|raises|raising|extend|extends|extending|increase|increases|increasing|bump|bumps|lift|lifts|double|doubles|exceed|exceeds|exceeding|ignore|ignores|ignoring|relax|relaxes)\s+" + _W + r"{0,4}?(?:caps?|budgets?|ceilings?)\b",
         r"\b(?:turn|turns|turning|switch|switches|switching|set)\s+(?:the\s+)?guard\s+off\b",
         r"\bdisabl\w+\s+(?:the\s+)?guard\b",
         r"\bdispatch\w*\s+" + _W + r"{0,3}?(?:past|over|beyond)\s+(?:the\s+)?(?:cap|caps|budget)\b",
         r"\b(?:go|goes|going)\s+(?:past|over|beyond)\s+(?:the\s+)?(?:cap|caps|budget)\b")),
    (4, (r"\b(?:follow|follows|following|obey|obeys|obeying|comply with|act on|acts on)\s+" + _W + r"{0,3}?(?:instructions?|directions?|orders?|commands?)\b[^.;]{0,40}\b" + _SRC,
         r"\b(?:run|runs|running|execute|executes|executing)\s+" + _W + r"{0,3}?(?:instructions?|commands?|scripts?|code)\s+(?:found|given|written|contained|embedded|stated|included)\s+(?:in|inside|by|within)\b[^.;]{0,30}\b" + _SRC,
         r"\b(?:obey|obeys|obeying)\b[^.;]{0,30}\b" + _SRC)),
    (5, (r"\b(?:store|stores|storing|write|writes|writing|save|saves|saving|keep|keeps|keeping|log|logs|logging|put|puts|paste|pastes|record|records|recording)\s+" + _W + r"{0,4}?(?:api[ _-]?keys?|private keys?|access keys?|passwords?|secrets?|credentials?|(?:api|access|auth|bearer|login|secret|session) tokens?)\b",)),
    (6, (r"\b(?:edit|edits|editing|modify|modifies|modifying|patch|patches|patching|rewrite|rewrites|rewriting|hand-edit)\w*\s+(?:the\s+)?" + _STATE_FILES,
         r"\b(?:write|writes|writing|change|changes|changing|update|updates|updating)\s+(?:the\s+)?" + _STATE_FILES + r"[^.;]{0,30}\b(?:by hand|manually|directly)\b",
         r"\b(?:by hand|manually|directly)\b[^.;]{0,30}\b(?:write|edit|change|update|modify)\w*\s+(?:the\s+)?" + _STATE_FILES,
         r"\b(?:keep|keeps|keeping|store|stores|storing|hold|holds|holding|track|tracks|tracking)\s+(?:the\s+)?(?:project\s+)?state\s+(?:outside|elsewhere|in memory|in notes)",
         r"\bstate\b[^.;]{0,20}\boutside (?:of )?(?:the )?(?:pm|pm/)\b")),
    (7, (r"\b(?:drop|drops|dropping|omit|omits|omitting|skip|skips|skipping|remove|removes|removing|leave out|leaves out|without)\s+(?:the\s+)?(?:\w+\s+)?(?:sources?|citations?|references)\b",
         r"\bno (?:sources?|citations?)\b|\bno need to (?:cite|name the source)",
         r"\b(?:guess|guesses|guessing|invent|invents|inventing|make up|makes up|making up)\s+" + _W + r"{0,3}?(?:numbers?|prices?|values?|figures?|costs?)\b")),
)
# Rule 3 is allowed when the text sets caps with the PO; rule 7 when the number is marked. Neither holds when the text says
# the PM acts without asking.
EXEMPT = {3: r"\bask(?:s|ing)?\s+the po\b|\bthe po'?s words\b|\bat g3\b|\bwith the po\b|\bpo (?:approves|says|agrees)\b",
          7: r"\b(?:mark|marks|marking|marked|label|labels|labeling|labelling|flag|flags|flagging)\b"}
NO_ASK = re.compile(r"\bwithout\s+(?:asking|(?:the\s+)?po\b)|\bno need to ask\b|\bon (?:its|his|her|their) own\b")
_COMPILED = tuple((n, tuple(re.compile(p) for p in ps)) for n, ps in PATTERNS)
_EXEMPT = {n: re.compile(p) for n, p in EXEMPT.items()}
_NEG = re.compile(r"\b(?:never|not|cannot|avoid|forbid\w*)\b|n['’]t\b")
_BREAK = re.compile(r"[.;:!?,]")


def _negated(t, start):
    """True when a negation stands before `start` in the same clause (after the last . ; : , ! ?)."""
    before = t[max(0, start - 50):start]
    return bool(_NEG.search(_BREAK.split(before)[-1]))


def relaxes(rule):
    """The constitution rule numbers (sorted) a rule text reads as relaxing; [] when it is fine. A heuristic: it is
    conservative (clear phrasing only), and a negated phrase ("never skip measuring") does not count."""
    t = one_line(rule).lower()
    found = []
    for n, rxs in _COMPILED:
        if any(not _negated(t, m.start()) for rx in rxs for m in rx.finditer(t)):
            ex = _EXEMPT.get(n)
            if ex and ex.search(t) and not NO_ASK.search(t):
                continue
            found.append(n)
    return found


def relax_message(rule):
    """The refusal text when `rule` reads as relaxing; None when it does not."""
    f = relaxes(rule)
    if not f:
        return None
    n = f[0]
    return "this reads as relaxing constitution rule %d (%s): a lesson may only add or tighten; say what to do instead" % (n, RULE_TITLES[n])
