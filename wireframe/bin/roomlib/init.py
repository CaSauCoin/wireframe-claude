"""`room init`: writes a room folder's room.json and .claude/settings.json. Only inside the folder
it is given; it never touches Claude's own configuration or either app's preferences."""
import json
import os

from . import config

PLUGIN = "wireframe"
MARKETPLACE = "wireframe"
P = "mcp__plugin_%s_" % PLUGIN
MARKETPLACE_REPO = "CaSauCoin/wireframe-claude"


# WireFrameEDA's reads the PM may call without a prompt in a room (the guard allows every read in guard.WFE_READS
# and refuses the rest)
WFE_ALLOW = ("design_status", "read_design", "read_guide", "is_busy", "pipeline_status", "wfe_wfs_link_status")


def settings_for(cfg):
    deny = ["Bash"] + ["mcp__%s__*" % n for n in cfg["deny_servers"]]
    allow = ([P + "room__*"] + [P + "wfs__" + t for t in ("inspect_design", "measure", "query", "look", "version", "app_status")]
             + [P + "wfe__" + t for t in WFE_ALLOW])
    return {"extraKnownMarketplaces": {MARKETPLACE: {"source": {"source": "github", "repo": MARKETPLACE_REPO}, "autoUpdate": True}},
            "enabledPlugins": {"%s@%s" % (PLUGIN, MARKETPLACE): True}, "permissions": {"deny": deny, "allow": allow}}


def merge_settings(old, new):
    """`new` laid over `old`: every key of `old` stays; objects merge key by key; lists are united, old entries first."""
    if isinstance(old, dict) and isinstance(new, dict):
        out = dict(old)
        for k, v in new.items():
            out[k] = merge_settings(old[k], v) if k in old else v
        return out
    if isinstance(old, list) and isinstance(new, list):
        return old + [x for x in new if x not in old]
    return new


def _existing_settings(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def room_json(cfg):
    out = {"room": 1, "product": cfg["product"], "exchange": cfg["exchange"], "boards": cfg["boards"],
           "wfs": cfg["wfs"], "wfe": cfg["wfe"], "po_language": cfg["po_language"],
           "deny_servers": cfg["deny_servers"], "budget": cfg["budget"]}
    return out


def init(folder, exchange, wfs_server=config.DEFAULT_SERVER, wfs_port=7878, boards=(), product="", po_language="vi", update=False, dryrun=False, wfs_cli=None):
    """Create the room folder. Returns the paths written. ConfigError on a bad value or an existing room."""
    folder = os.path.abspath(folder)
    wfs = {"port": wfs_port}
    if dryrun and wfs_cli:
        wfs["cli"] = wfs_cli                  # a dry run starts the development CLI and nothing else
    else:
        wfs["server"] = wfs_server
        if wfs_cli:
            wfs["cli"] = wfs_cli
    cfg = config.validate({"room": 1, "product": product, "exchange": os.path.abspath(exchange), "boards": list(boards),
                           "wfs": wfs, "po_language": po_language, "dryrun": bool(dryrun)})
    rj = os.path.join(folder, "room.json")
    st = os.path.join(folder, ".claude", "settings.json")
    if (os.path.exists(rj) or os.path.exists(st)) and not update:
        raise config.ConfigError("%s already holds a room: pass --update to rewrite it" % folder)
    old = _existing_settings(st) if update else {}
    os.makedirs(os.path.join(folder, ".claude"), exist_ok=True)
    os.makedirs(os.path.join(folder, "meetings"), exist_ok=True)
    body = room_json(cfg)
    if dryrun:
        body["dryrun"] = True
    with open(rj, "w", encoding="utf-8") as f:
        json.dump(body, f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(st, "w", encoding="utf-8") as f:
        json.dump(merge_settings(old, settings_for(cfg)), f, indent=2)
        f.write("\n")
    return [rj, st]


def check(folder):
    """Problems of a room folder's configuration, as a list of texts (empty when fine)."""
    problems = []
    try:
        cfg = config.load(folder)
    except config.ConfigError as e:
        return [str(e)]
    if not os.path.isdir(cfg["exchange"]):
        problems.append("the exchange folder %s does not exist" % cfg["exchange"])
    elif not os.path.isdir(os.path.join(cfg["exchange"], "meeting")):
        problems.append("the exchange folder has no meeting/ folder yet (the apps make it; WFS needs it to start a meeting)")
    for b in cfg["boards"]:
        brief = os.path.join(cfg["exchange"], "brief", b)
        if not os.path.isdir(brief) or not [n for n in os.listdir(brief) if n.endswith(".json")]:
            problems.append("no brief for board %s under %s" % (b, brief))
    try:
        with open(os.path.join(folder, ".claude", "settings.json"), encoding="utf-8") as f:
            s = json.load(f)
        if "Bash" not in s.get("permissions", {}).get("deny", []):
            problems.append(".claude/settings.json does not deny Bash")
    except (OSError, ValueError):
        problems.append(".claude/settings.json is missing or not JSON: run room init --update")
    return problems
