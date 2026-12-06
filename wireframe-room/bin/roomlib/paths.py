"""Path rules: every path is resolved (symlinks included) and must stay inside an allowed folder."""
import os


class PathRefused(ValueError):
    pass


def inside(path, *roots):
    """The resolved `path`, if it is inside one of `roots` (resolved too); otherwise PathRefused."""
    if not isinstance(path, str) or not path or "\0" in path:
        raise PathRefused("not a usable path")
    real = os.path.realpath(path)
    for root in roots:
        if not root:
            continue
        r = os.path.realpath(root)
        if real == r or real.startswith(r.rstrip(os.sep) + os.sep):
            return real
    raise PathRefused("path is outside the room folder and the exchange folder")
