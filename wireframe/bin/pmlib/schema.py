"""A small JSON Schema checker: type, required, properties, additionalProperties, enum, const, items, minimum, maximum,
exclusiveMinimum, minLength, maxLength, pattern, minItems, maxItems. No $ref. validate() returns the errors, each naming its path."""
import re

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _same(a, b):
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def _check(v, s, path, errs):
    if not isinstance(s, dict):
        return
    t = s.get("type")
    if t is not None:
        names = t if isinstance(t, list) else [t]
        if not any(_TYPES.get(n, lambda _: False)(v) for n in names):
            errs.append("%s: expected %s, got %s" % (path, "|".join(names), type(v).__name__))
            return
    if "enum" in s and not any(_same(v, e) for e in s["enum"]):
        errs.append("%s: %r is not one of %s" % (path, v, s["enum"]))
    if "const" in s and not _same(v, s["const"]):
        errs.append("%s: must be %r" % (path, s["const"]))
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]:
            errs.append("%s: %s is below the minimum %s" % (path, v, s["minimum"]))
        if "exclusiveMinimum" in s and v <= s["exclusiveMinimum"]:
            errs.append("%s: %s must be above %s" % (path, v, s["exclusiveMinimum"]))
        if "maximum" in s and v > s["maximum"]:
            errs.append("%s: %s is above the maximum %s" % (path, v, s["maximum"]))
    if isinstance(v, str):
        if "minLength" in s and len(v) < s["minLength"]:
            errs.append("%s: shorter than %d" % (path, s["minLength"]))
        if "maxLength" in s and len(v) > s["maxLength"]:
            errs.append("%s: longer than %d" % (path, s["maxLength"]))
        if "pattern" in s and not re.search(s["pattern"], v):
            errs.append("%s: does not match %s" % (path, s["pattern"]))
    if isinstance(v, list):
        if "minItems" in s and len(v) < s["minItems"]:
            errs.append("%s: fewer than %d items" % (path, s["minItems"]))
        if "maxItems" in s and len(v) > s["maxItems"]:
            errs.append("%s: more than %d items" % (path, s["maxItems"]))
        if isinstance(s.get("items"), dict):
            for i, x in enumerate(v):
                _check(x, s["items"], "%s[%d]" % (path, i), errs)
    if isinstance(v, dict):
        for k in s.get("required", []):
            if k not in v:
                errs.append("%s: missing required %s" % (path, k))
        props = s.get("properties", {})
        for k, x in v.items():
            if k in props:
                _check(x, props[k], "%s.%s" % (path, k), errs)
            elif s.get("additionalProperties") is False:
                errs.append("%s: unexpected property %s" % (path, k))
            elif isinstance(s.get("additionalProperties"), dict):
                _check(x, s["additionalProperties"], "%s.%s" % (path, k), errs)


def validate(obj, schema, path="$"):
    errs = []
    _check(obj, schema, path, errs)
    return errs
