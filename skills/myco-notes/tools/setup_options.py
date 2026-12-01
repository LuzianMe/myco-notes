#!/usr/bin/env python3
"""setup-options: the one list of the options a notes repository has, with what is on, what the owner declined and what was never asked.

  tools/setup-options [--root DIR]                 every option with its status
  tools/setup-options --ask [--since VERSION]      only the options still to ask the owner about (not asked, or "later"): a ready-to-show numbered
                                                   list (one short question per line, recommendation under it) between two marker lines;
                                                   --since limits it to options newer than a kit version; --details prints how each is done (for the agent)
  tools/setup-options --apply ID [--value TEXT]    turn an option on (map-wiki, solo, trailer, mirror) and record it
  tools/setup-options --record ID STATUS [--note TEXT]   write the owner's answer: on, declined or later

The first run (modes/setup.md), the update (relocate) and the health check (doctor) all read this list, so a new feature is offered to the
owner in each of them. The answers are kept in <notes>/setup-status.md (one table row per option). A test fails when a setting of
.myco-notes.conf is neither on this list nor in a group named here, so a new setting cannot be forgotten.
Exit: 0 done, 2 usage or an unknown option.
"""
import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import _myco  # noqa: E402

STATUSES = ("on", "declined", "later")

# Options: id, since (kit version that has it), title, the question (one line, plain words), the recommended answer, how to turn it on,
# the conf keys it owns, and whether it is experimental. detect(root, conf, map_cfg) -> True/False/None (None: only the owner's answer counts).
OPTIONS = [
    dict(id="markdown", short="Install the Python package `markdown` for fully formatted map pages? (needs the network, installs for your user only; without it pages show plain text)", since="0.47.0", title="The 'markdown' Python package (fully formatted map pages)",
         ask="The Python package 'markdown' is not installed. The map and the wiki still work, but each note is shown as plain text (its links still work); with the package the pages are fully formatted (headings, tables, lists). Install it for your user (python3 -m pip install --user markdown; it needs the network and changes nothing in the notes)?",
         recommend="yes", enable="the agent runs python3 -m pip install --user markdown only on the owner's yes (never --break-system-packages: if pip refuses, use a virtual environment or pipx and say so); then --record markdown on",
         keys=[], experimental=False),
    dict(id="map-wiki", short="Show the notes map as a wiki (tree of groups, search, backlinks) instead of the plain map?", since="0.43.0", title="Notes map as a wiki",
         ask="Show the notes map as a wiki (tree of groups, search across the text, what links here, recent changes) instead of the plain map? The network view (graph.html) comes with both.",
         recommend="yes", enable="setup-options --apply map-wiki", keys=[], experimental=False),
    dict(id="map-colours", short="Use your own colours and font for the wiki?", since="0.43.0", title="Own colours for the wiki",
         ask="Give the wiki your own colours, font and corner radius? (The reader can still pick one of nine built-in themes in the browser.)",
         recommend="later", enable="add \"theme\" to .myco-notes-map.json (docs/REFERENCE.md section 7)", keys=[], experimental=False),
    dict(id="map-build", short="Build the map now and show where to open it?", since="0.1.0", title="Build the map now and open it",
         ask="Build the map now and show where to open it (map/index.html and map/graph.html)?",
         recommend="yes", enable="python3 <tools>/build-notes-map.py", keys=[], experimental=False),
    dict(id="solo", short="Let an agent merge its own pull requests once the checks pass? (only if you use pull requests)", since="0.30.0", title="Solo repository (the agent merges its own pull requests)",
         ask="Is this a solo repository, so an agent that works through a pull request may merge it itself once the check passes? (Only if you use pull requests at all.)",
         recommend="no (keep a human merge)", enable="setup-options --apply solo", keys=["SOLO"], experimental=False),
    dict(id="team", short="Share the notes with a team? (experimental: never tried with a real team)", since="0.17.0", title="Sharing the notes with a team",
         ask="Will others work in these notes? Then the notes go into a private repository on GitHub or similar, with a check on every pull request. EXPERIMENTAL: this has not been tried with a real team yet.",
         recommend="not now (solo first)", enable="docs/TEAM.md; teammates run <tools>/setup-clone after cloning", keys=[], experimental=True),
    dict(id="trailer", short="Add a Co-Authored-By line to commits the agent makes?", since="0.20.0", title="Mark commits made by the agent",
         ask="Add a 'Co-Authored-By' line to commits the agent makes, so history shows which were made with an agent?",
         recommend="yes", enable="setup-options --apply trailer --value \"Co-Authored-By: Name <address>\"", keys=["AGENT_TRAILER"], experimental=False),
    dict(id="mirror", short="Keep a second copy of the notes on another machine, a disk or a private git repository?", since="0.9.0", title="A second copy of the notes",
         ask="Keep a second copy of the notes on another machine, a disk or a private git repository, in case this computer fails?",
         recommend="yes, when you have a place for it", enable="setup-options --apply mirror --value TARGET, then <tools>/mirror-push",
         keys=["MIRROR_TARGET", "MIRROR_SCOPE", "MIRROR_STRICT", "MIRROR_VERIFY", "POST_PUSH_CMDS"], experimental=False),
    dict(id="restore-drill", short="Run a restore drill once to prove the second copy restores? (needs the second copy first)", since="0.9.0", title="Prove the second copy restores",
         ask="Run a restore drill once (ten minutes) to prove the copy can be restored?",
         recommend="yes, after the second copy exists", enable="<tools>/restore-drill <restored dir>", keys=[], experimental=False),
    dict(id="seed-docs", short="Fill the first notes from your README, docs or earlier chat summaries?", since="0.20.0", title="Fill the first notes from what the project already has",
         ask="Fill the first notes from the project's README, docs or earlier chat summaries you point me to? (Facts are marked 'not verified' until checked.)",
         recommend="yes if such documents exist", enable="read them, write state.md and the area notes, one commit", keys=[], experimental=False),
    dict(id="project-pointer", short="Add one line to the project's own AGENTS.md so sessions started there find the notes?", since="0.20.0", title="A pointer in the project's own AGENTS.md",
         ask="Add one line to the project's own AGENTS.md (or CLAUDE.md) so a session started in the project knows the notes exist and updates them?",
         recommend="yes", enable="one line in the project's AGENTS.md", keys=[], experimental=False),
]

# Settings the first run asks in its first round (bootstrap writes them), settings that keep their defaults, and advanced ones.
BASICS = ["KIT_VERSION", "FORMAT_VERSION", "MYCO_DIR", "NOTES_DIR", "TOOLS_DIR", "DOCS_DIR", "MAP_DIR", "DATA_DIRS", "NEW_FOLDERS", "TIMEZONE"]
DEFAULTS = ["STATE_FILE", "HISTORY_DIRS", "MAX_NOTE_KB", "ENTRY_WARN_KB", "STALE_DAYS", "RESUME_BUDGET", "REVIEW_FULL_DAYS", "CHECK_SH", "CHECK_PY", "SECRET_ALLOW_FILE"]
ADVANCED = ["SYNC_GLOBS", "SYNC_CMD"]

HEAD = """---
summary: Which Myco Notes options are on, declined or postponed for this repository, with the date; read when asked to finish the setup or what else the notes can do
---
# Setup status

Written by `{tools}/setup-options`; the owner's answers to the first run's questions. An option marked `later` or missing is asked again when the owner wants to finish the setup (say "finish setting up the notes" or "what else can Myco Notes do?").

| Option | Status | Date | Note |
|---|---|---|---|
"""


def by_id(oid):
    for o in OPTIONS:
        if o["id"] == oid:
            return o
    return None


def covered_keys():
    """Every conf setting the list accounts for."""
    return set(BASICS + DEFAULTS + ADVANCED + [k for o in OPTIONS for k in o["keys"]])


def conf_template_keys(text):
    """The settings named in a .myco-notes.conf text, commented examples such as '# STATE_FILE=state.md' included."""
    return set(re.findall(r"^#?[ \t]*([A-Z][A-Z0-9_]+)=", text, re.M))


def paths(root):
    lay = _myco.layout(root)
    return lay, os.path.join(root, *lay["notes"].split("/"), "setup-status.md")


def read_status(path):
    out = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"^\|\s*`?([a-z-]+)`?\s*\|\s*([a-z]*)\s*\|\s*([0-9-]*)\s*\|(.*)\|\s*$", line)
                if m and m.group(1) != "option":
                    out[m.group(1)] = (m.group(2), m.group(3), m.group(4).strip())
    return out


def write_status(root, status):
    lay, path = paths(root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = []
    for o in OPTIONS:
        st, date, note = status.get(o["id"], ("", "", ""))
        rows.append(f"| {o['id']} | {st} | {date} | {note} |")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(HEAD.format(tools=lay["tools"]) + "\n".join(rows) + "\n")


def load_map_cfg(root):
    try:
        with open(os.path.join(root, ".myco-notes-map.json"), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def markdown_installed():
    """Whether the interpreter that runs the tools can import the 'markdown' package (the map uses it for formatted pages)."""
    try:
        import importlib
        importlib.import_module("markdown")
        return True
    except Exception:
        return False


def detect(oid, root, conf, mcfg):
    if oid == "markdown":
        return markdown_installed()
    lay = _myco.layout(root, conf)
    if oid == "map-wiki":
        return mcfg.get("layout") == "wiki"
    if oid == "map-colours":
        return bool(mcfg.get("theme"))
    if oid == "map-build":
        return os.path.isfile(os.path.join(root, *lay["map"].split("/"), "index.html"))
    if oid == "solo":
        return conf.get("SOLO", "0").strip() == "1"
    if oid == "team":
        return bool(_myco.git("-C", root, "remote").stdout.strip())
    if oid == "trailer":
        return bool(conf.get("AGENT_TRAILER", "").strip())
    if oid == "mirror":
        return bool(conf.get("MIRROR_TARGET", "").strip())
    return None


def states(root):
    """[(option, state)] with state on / declined / later / not asked: what is detected counts, otherwise the owner's recorded answer."""
    conf = _myco.load_conf(root)
    mcfg = load_map_cfg(root)
    rec = read_status(paths(root)[1])
    out = []
    for o in OPTIONS:
        on = detect(o["id"], root, conf, mcfg)
        st = rec.get(o["id"], ("", "", ""))[0]
        out.append((o, "on" if on else (st if st in STATUSES else "not asked")))
    return out


def apply_option(root, oid, value):
    conf_path = os.path.join(root, ".myco-notes.conf")

    def set_key(key, val):
        with open(conf_path, encoding="utf-8", newline="") as fh:
            text = fh.read()
        with open(conf_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(_myco.set_conf_key(text, key, val))

    if oid == "map-wiki":
        cfg = load_map_cfg(root)
        cfg["layout"] = "wiki"
        with open(os.path.join(root, ".myco-notes-map.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(cfg, fh, indent=2)
            fh.write("\n")
    elif oid == "solo":
        set_key("SOLO", "1")
    elif oid == "trailer":
        if not value:
            return "trailer needs --value \"Co-Authored-By: Name <address>\""
        set_key("AGENT_TRAILER", value.replace('"', "'"))
    elif oid == "mirror":
        if not value:
            return "mirror needs --value TARGET (a folder, git:URL or user@host:/path)"
        set_key("MIRROR_TARGET", value)
    else:
        return f"{oid} has nothing to apply by a command; see: {by_id(oid)['enable']}"
    return None


def record(root, oid, st, note=""):
    _, path = paths(root)
    status = read_status(path)
    status[oid] = (st, datetime.date.today().isoformat(), note.replace("|", "/").replace("\n", " "))
    write_status(root, status)


def main():
    _myco.utf8_console()
    ap = argparse.ArgumentParser(prog="setup-options", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--ask", action="store_true")
    ap.add_argument("--since", default="")
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--apply", metavar="ID")
    ap.add_argument("--value", default="")
    ap.add_argument("--record", nargs=2, metavar=("ID", "STATUS"))
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    a.root = _myco.default_root(a.root, HERE)
    root = _myco.toplevel(os.path.abspath(a.root))
    if not root or not os.path.isfile(os.path.join(root, ".myco-notes.conf")):
        print(f"setup-options: {os.path.abspath(a.root)} is not a Myco Notes repository; run it from inside the notes repository, call it by its full path, or pass --root DIR", file=sys.stderr)
        return 2
    if a.record or a.apply:
        oid = a.apply or a.record[0]
        if not by_id(oid):
            print(f"setup-options: unknown option {oid}; known: " + ", ".join(o["id"] for o in OPTIONS), file=sys.stderr)
            return 2
        if a.record and a.record[1] not in STATUSES:
            print("setup-options: STATUS is on, declined or later", file=sys.stderr)
            return 2
        if a.apply:
            err = apply_option(root, oid, a.value)
            if err:
                print("setup-options: " + err, file=sys.stderr)
                return 2
            record(root, oid, "on", a.note)
            print(f"setup-options: {oid} is on and recorded (not committed: commit with notes-commit)")
        else:
            record(root, oid, a.record[1], a.note)
            print(f"setup-options: {oid}: {a.record[1]} recorded (not committed)")
        return 0
    st = states(root)
    if a.ask:
        todo = [(o, s) for o, s in st if s in ("not asked", "later") and _myco.vkey(o["since"]) > _myco.vkey(a.since or "0")]
        if not todo:
            print("setup-options: nothing left to ask" + (f" about options newer than {a.since}" if a.since else ""))
            return 0
        if a.details:
            print("Details per option (for the agent; do not show this to the owner):")
            for i, (o, s) in enumerate(todo, 1):
                print(f"{i}. [{o['id']}] {o['ask']}  (recommended: {o['recommend']}; how: {o['enable']})" + (" EXPERIMENTAL" if o["experimental"] else ""))
            return 0
        print("FOR THE AGENT: show the owner ONLY the block between the lines, as it is: a numbered list, one question per line, a blank line between questions,")
        print("never joined into a paragraph. Then STOP and wait for the answer: fill no notes and apply nothing before it. Map each number to the id below,")
        print("apply or record per answer (--apply ID, --record ID on|declined|later), ask for a value (trailer, mirror) only after a yes. --details shows how each is done.")
        print("Numbers -> ids: " + ", ".join(f"{i}={o['id']}" for i, (o, _s) in enumerate(todo, 1)))
        print("----- show the owner exactly this -----")
        for i, (o, s) in enumerate(todo, 1):
            print(f"{i}. {o['short']}\n   Recommended: {o['recommend']}" + (" (asked before: later)" if s == "later" else "") + "\n")
        print('Reply like "1 yes, 2 later, 3 no", or "defaults" to take every recommendation.')
        print("----- end -----")
        return 0
    print(f"setup-options: {root}")
    for o, s in st:
        print(f"  {s:<9} {o['id']:<15} {o['title']}" + (" (experimental)" if o["experimental"] else ""))
    left = sum(1 for _, s in st if s in ("not asked", "later"))
    print(f"setup-options: {left} option(s) not decided; run with --ask to see the questions" if left else "setup-options: every option has an answer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
