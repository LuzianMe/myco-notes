#!/usr/bin/env python3
"""Cross-platform test (Linux, macOS, Windows) that needs no bash: copies ONLY the skill folder to a temporary place, then
bootstraps a notes repository from that copy and exercises the real launchers (the .cmd files on Windows). Exit 0 = all passed.
--platform: only the checks that can differ between platforms (CI's Windows and macOS jobs); the content checks run on Linux."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

sys.dont_write_bytecode = True   # the test imports _myco from the project under test; that must not leave a __pycache__ there

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(REPO, "skills", "myco-notes")
WIN = os.name == "nt"
PLATFORM = "--platform" in sys.argv[1:]   # only the checks that depend on the platform (launchers, hooks, paths, git); CI on Windows and macOS
MY = "myco-notes"
passed = failed = 0

os.environ.update(GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="t@example.com")


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS {name}")
    else:
        failed += 1
        print(f"  FAIL {name}" + (f"\n       {detail}" if detail else ""))


def run(cmd, cwd, stdin=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", input=stdin)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def git(cwd, *a):
    return run(["git", *a], cwd)


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, encoding="utf-8", newline="") as fh:
        fh.write(text)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def pycache_dirs(root):
    return [dp for dp, dn, _fn in os.walk(root) if "__pycache__" in dn and ".git" not in dp.split(os.sep)]


def _data_dirs(conf_text):
    """The names listed in DATA_DIRS of a conf file's text."""
    for line in conf_text.splitlines():
        if line.startswith("DATA_DIRS="):
            return line.split("=", 1)[1].strip().strip('"').split()
    return []


def references_agree(tmp, kit, label, notes_dir, conf_head, graph_data):
    """One note per reference; the lint's missing notes, graph.html's and the wiki pages' must be the same set, as expected."""
    root = os.path.join(tmp, "refs-" + notes_dir)
    write(os.path.join(root, ".myco-notes.conf"), conf_head + 'DATA_DIRS="scripts other"\n')
    for f in ("scripts/hermes/SOUL.md", "scripts/TWICE.md", "other/TWICE.md", "node_modules/pkg/vendored.md", notes_dir + "/plans/beside.md", notes_dir + "/plans/deeper/below.md"):
        write(os.path.join(root, *f.split("/")), "# x\n")
    write(os.path.join(root, notes_dir, "state.md"), "# State\n")
    ignored = "accepted-gone.md"
    write(os.path.join(root, ".myco-notes-lint-ignore"),
          "# accepted by the owner\naccepted-gone\\.md\n^" + notes_dir + "/plans/twolines\\.md:2 reference to missing note `half-accepted\\.md`\n")
    cases = [   # (note name, the reference, missing?, what it is)
        ("bare-data", "SOUL.md", False, "a bare name that only a data folder holds"),
        ("path-data", "scripts/hermes/SOUL.md", False, "a full path into a data folder"),
        ("at-data", "@SOUL.md", False, "the same with a leading @"),
        ("shared", "TWICE.md", False, "a bare name two files share (the lint calls it ambiguous, not missing)"),
        ("bare-note", "beside.md", False, "a bare name of a note"),
        ("relative", "deeper/below.md", False, "a path from the folder of the note itself"),
        ("generated", notes_dir + "/map/raw/x.md" if conf_head else "notes-map/raw/x.md", False, "a page of the generated map"),
        ("accepted", ignored, False, "a reference silenced in .myco-notes-lint-ignore"),
        ("wrong-folder", "nowhere/state.md", True, "a wrong folder although a note has that name"),
        ("wrong-case", notes_dir + "/State.md", True, "the wrong case of a real path (also on macOS and Windows)"),
        ("vendored-path", "node_modules/pkg/vendored.md", True, "a path into another tool's folder"),
        ("vendored-name", "vendored.md", True, "a name only another tool's folder holds"),
        ("nothing", "ghost.md", True, "a name nothing has"),
    ]
    for name, tok, _missing, _why in cases:
        write(os.path.join(root, notes_dir, "plans", name + ".md"), f"# {name}\nSee `{tok}`.\n")
    write(os.path.join(root, notes_dir, "plans", "twolines.md"), "# Two lines\nAccepted here: `half-accepted.md`.\nBut not here: `half-accepted.md`.\n")
    write(os.path.join(root, notes_dir, "plans", "fenced.md"), "# Fenced\n```\n`ghost-in-code.md`\n```\n")
    cases += [("twolines", "half-accepted.md", True, "a reference accepted on one line only"), ("fenced", "ghost-in-code.md", False, "a name inside a code block")]
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "references fixture")
    tool = lambda n, *a: run([sys.executable, os.path.join(kit, "tools", n), "--root", root, *a], root)
    out_dir = os.path.join(tmp, "refs-out-" + notes_dir)

    def lint_missing(text, name):
        head = f"{notes_dir}/plans/{name}.md:"
        return sorted({l.split("`")[1] for l in text.splitlines() if head in l and "reference to missing note" in l})

    _rc, lint = tool("notes-lint.py")
    rc, out = tool("build-notes-map.py", "--out", out_dir)
    check(f"{label}: lint and map run on the fixture", "notes-lint:" in lint and rc == 0, lint + out)
    _h, g = graph_data(out_dir, ".")
    nodes = {n["rel"]: n for n in g["nodes"]}
    rc, out = tool("build-notes-map.py", "--layout", "wiki", "--out", out_dir + "-wiki")
    for name, tok, missing, why in cases:
        want = [tok.lstrip("@")] if missing else []
        rel = f"{notes_dir}/plans/{name}.md"
        page = read(os.path.join(out_dir + "-wiki", "p", rel[:-3].replace("/", "-") + ".html"))
        shown = re.findall(r"<code>([^<]+)</code>", page.split("<b>Missing references:</b>")[1].split("</p>")[0]) if "<b>Missing references:</b>" in page else []
        got = (lint_missing(lint, name), nodes[rel].get("miss", []), shown)
        check(f"{label}: {why}: {'missing' if missing else 'not missing'} in the lint, graph.html and the wiki", got == (want, want, want), f"lint, graph, wiki = {got}")
    rc, out = tool("build-notes-map.py", "--public", "--out", out_dir + "-public")
    public = read(os.path.join(out_dir + "-public", "graph.html"))
    data = re.search(r'<script id="data" type="application/json">(.*?)</script>', public, re.S).group(1)
    leaked = [w for w in ("SOUL", "TWICE", "ghost", "nowhere", "vendored", "half-accepted", '"miss"') if w in data]
    check(f"{label}: the public graph holds no file name and no missing reference", rc == 0 and not leaked, str(leaked) + out)
    write(os.path.join(root, ".myco-notes-lint-ignore"), "accepted-gone\\.md\n([unclosed\n")
    rc, out = tool("build-notes-map.py", "--out", out_dir)
    nodes = {n["rel"]: n for n in graph_data(out_dir, ".")[1]["nodes"]}
    check(f"{label}: a broken ignore file stops the lint, while the map says so, builds and marks everything missing",
          tool("notes-lint.py")[0] == 3 and rc == 0 and ".myco-notes-lint-ignore" in out and nodes[f"{notes_dir}/plans/accepted.md"].get("miss") == [ignored], out)


def main():
    tmp = tempfile.mkdtemp(prefix="myco-native-")
    try:
        kit = os.path.join(tmp, "skill-only")
        shutil.copytree(SKILL, kit, ignore=shutil.ignore_patterns("__pycache__"))

        def L(root, name, tools="tools"):  # the launcher a user would type
            p = os.path.join(root, *tools.split("/"), name)
            return [p + ".cmd"] if WIN else [p]

        T = MY + "/tools"
        proj = os.path.join(tmp, "proj")
        print("bootstrap (from the copied skill folder only; default single-folder layout)")
        rc, out = run(L(kit, "bootstrap") + [proj, "--name", "Demo", "--owner", "Tester", "--tz", "UTC", "--data-dir", "files-input", "--data-dir", "files-output"], tmp)
        check("bootstrap runs", rc == 0, out)
        gs = read(os.path.join(proj, MY, "getting-started.md"))
        check("first run: the owner's page is written, linked from AGENTS.md and printed (their part, their options), apart from the agent's steps",
              "## Your part" in gs and "{{" not in gs and "getting-started.md" in read(os.path.join(proj, "AGENTS.md"))
              and "For the owner" in out and "## Your part" in out and "## Your options" in out
              and out.index("## What you can say") < out.index("Next, for the agent"), out[-1500:])
        check("baseline commit exists", "Baseline" in git(proj, "log", "--oneline")[1])
        check("placeholders filled", all("{{" not in read(os.path.join(proj, f)) for f in ("AGENTS.md", ".myco-notes.conf", ".gitignore", ".github/CODEOWNERS", ".github/pull_request_template.md"))
              and "{{TOOLS_DIR}}" not in read(os.path.join(proj, ".github", "workflows", "notes-check.yml")))
        sys.path.insert(0, os.path.join(SKILL, "tools"))
        import _myco
        bad = []
        for d in ("FORMAT", "METHODOLOGY", "REFERENCE", "TEAM"):   # the kit's documents are notes in the map: they carry a header like any note (method 10.1)
            fm, end = _myco.frontmatter(read(os.path.join(proj, MY, "docs", d + ".md")))
            if not (0 < len(fm.get("summary", ("",))[0]) <= _myco.SUMMARY_MAX) or fm.get("area", ("",))[0] != "Kit documents" or not end:
                bad.append(d)
        check("the kit's four documents start with a header: a summary of at most 200 characters, and the area Kit documents", not bad, str(bad))
        check("hooks path is versioned", git(proj, "config", "core.hooksPath")[1].strip() == T + "/hooks")
        check("bootstrap launcher not copied", not os.path.exists(os.path.join(proj, MY, "tools", "bootstrap.py")))
        check("team files present", all(os.path.exists(os.path.join(proj, p)) for p in (".github/workflows/notes-check.yml", MY + "/docs/TEAM.md", ".gitattributes")))
        check("one folder holds notes, tools and docs", all(os.path.isdir(os.path.join(proj, MY, d)) for d in ("plans", "tools", "docs")) and not os.path.exists(os.path.join(proj, "notes")) and not os.path.exists(os.path.join(proj, "tools")))
        check("root keeps only entry files, the folder and project data", sorted(x for x in os.listdir(proj) if x != ".git") == sorted([".gitattributes", ".github", ".gitignore", ".myco-notes.conf", "AGENTS.md", "CLAUDE.md", MY, "files-input", "files-output"]))
        check("conf records the layout", all(f"{k}=" in read(os.path.join(proj, ".myco-notes.conf")) for k in ("MYCO_DIR", "NOTES_DIR", "TOOLS_DIR", "DOCS_DIR", "MAP_DIR")) and "MYCO_DIR=myco-notes" in read(os.path.join(proj, ".myco-notes.conf")))
        check("AGENTS.md names the new paths", MY + "/working-agreement.md" in read(os.path.join(proj, "AGENTS.md")) and T + "/notes-commit" in read(os.path.join(proj, "AGENTS.md")))
        check("data folders are gitignored", git(proj, "check-ignore", "-q", "files-input")[0] == 0 and git(proj, "check-ignore", "-q", "files-output")[0] == 0)

        NC = L(proj, "notes-commit", T)
        print("notes-commit")
        write(os.path.join(proj, MY, "state.md"), "\n- native test change\n", "a")
        rc, out = run(L(proj, "notes-commit", T) + ["Record the native test change and why"], proj)
        check("commit with message", rc == 0 and "Record the native test change" in out, out)
        rc, out = run(L(proj, "notes-commit", T) + ["again"], proj)
        check("clean repository says nothing to commit", "nothing to commit" in out, out)
        bad = os.path.join(proj, MY, "scripts", "broken.py")
        write(bad, "def (:\n")
        rc, out = run(L(proj, "notes-commit", T) + ["broken script"], proj)
        check("syntax error blocks the commit", rc != 0, out)
        os.remove(bad)
        git(proj, "reset", "-q")

        print("pre-commit hook (run by git through its own sh)")
        leak = os.path.join(proj, MY, "secret-test.md")
        write(leak, "api_key = AbCdEfGhIjKlMnOpQrStUvWx12\n")
        rc, out = run(L(proj, "notes-commit", T) + ["add a secret"], proj)
        check("secret is refused", rc != 0 and "possible secret" in out, out)
        os.remove(leak)
        git(proj, "reset", "-q")
        key = os.path.join(proj, MY, "key-test.md")
        write(key, "-----BEGIN RSA " + "PRIVATE KEY-----\nabc\n")   # built at run time, so this file holds no key-shaped text
        rc, out = run(L(proj, "notes-commit", T) + ["add a key"], proj)
        check("private key block is refused", rc != 0, out)
        os.remove(key)
        git(proj, "reset", "-q")
        check("repository is clean again", git(proj, "status", "--porcelain")[1].strip() == "")

        print("lint and map")
        lint = [sys.executable, os.path.join(proj, MY, "tools", "notes-lint.py")]
        rc, out = run(lint, proj)
        check("lint runs", rc in (0, 1) and "notes-lint:" in out, out)
        rc, out = run([sys.executable, os.path.join(proj, MY, "tools", "build-notes-map.py")], proj)
        check("map builds inside the one folder", rc == 0 and os.path.exists(os.path.join(proj, MY, "map", "index.html")), out)
        check("the classic map is the default: no wiki files", not os.path.exists(os.path.join(proj, MY, "map", "assets")) and not os.path.exists(os.path.join(proj, MY, "map", "recent.html")))
        rc, out = run([sys.executable, os.path.join(proj, MY, "tools", "build-notes-map.py"), "--layout", "wiki"], proj)
        check("the project's own copy of the tools builds the wiki layout, with the mycelium view",
              rc == 0 and all(os.path.isfile(os.path.join(proj, MY, "map", *f.split("/"))) for f in ("index.html", "recent.html", "graph.html", "assets/wiki.css", "assets/wiki.js", "assets/nav.js", "assets/search.js")), out)
        rc, out = run([sys.executable, os.path.join(proj, MY, "tools", "build-notes-map.py")], proj)
        check("and the next build without the option is classic again", rc == 0 and not os.path.exists(os.path.join(proj, MY, "map", "assets")), out)
        sys.path.insert(0, os.path.join(proj, MY, "tools"))
        import _myco as _m
        check("STATE_FILE defaults to state.md", _m.layout(proj)["state"] == "state.md")
        check("STATE_FILE can name the master record", _m.layout(proj, {"MYCO_DIR": "myco-notes", "STATE_FILE": "homelab.md"})["state"] == "homelab.md")
        sys.path.pop(0)
        check("map is gitignored", git(proj, "check-ignore", "-q", MY + "/map")[0] == 0)
        check("map is not read as notes by the lint", "map/" not in run(lint, proj)[1])

        print("mycelium view (graph.html)")
        import json, re as _re
        def graph_data(root_dir, map_dir):
            h = read(os.path.join(root_dir, *map_dir.split("/"), "graph.html"))
            return h, json.loads(_re.search(r'<script id="data" type="application/json">(.*?)</script>', h, _re.S).group(1).replace("<\\/", "</"))
        write(os.path.join(proj, MY, "plans", "graph-test.md"), "# Graph Test Note\nSee `state.md`. The unique phrase is zebra-unique-phrase-8812 and `no-such-note.md` is missing.\n")
        write(os.path.join(proj, MY, "plans", "graph-hub.md"), "# Hub\nThe centre of the test.\n")
        for x in ("a", "b", "c"):
            write(os.path.join(proj, MY, "plans", f"graph-{x}.md"), f"# Spoke {x}\nSee `graph-hub.md`.\n")
        rc, out = run(NC + ["Add a note for the graph test"], proj)
        git(proj, "mv", MY + "/plans/graph-test.md", MY + "/plans/graph-renamed.md")
        write(os.path.join(proj, MY, "plans", "graph-renamed.md"), "\nMore text.\n", "a")
        rc, out = run(NC + ["Rename and touch the graph test note"], proj)
        rc, out = run([sys.executable, os.path.join(proj, MY, "tools", "build-notes-map.py")], proj)
        check("the map build also writes graph.html", rc == 0 and "graph:" in out and os.path.exists(os.path.join(proj, MY, "map", "graph.html")), out)
        h, g = graph_data(proj, MY + "/map")
        nodes = {n["rel"]: n for n in g["nodes"]}
        gn = nodes.get(MY + "/plans/graph-renamed.md")
        check("every note is a node, with title and path only", gn is not None and gn["title"] == "Graph Test Note" and len(g["nodes"]) >= 8, str(sorted(nodes)))
        check("the text of a note is not written into the page", "zebra-unique-phrase-8812" not in h and "More text" not in h)
        check("a mention becomes a link", any({g["nodes"][e[0]]["rel"], g["nodes"][e[1]]["rel"]} == {MY + "/plans/graph-renamed.md", MY + "/state.md"} for e in g["edges"]), str(g["edges"][:5]))
        def weight(src, dst):   # an edge is [a, b, weight a->b, weight b->a]
            for e in g["edges"]:
                ra, rb = g["nodes"][e[0]]["rel"], g["nodes"][e[1]]["rel"]
                if (ra, rb) == (src, dst):
                    return e[2]
                if (rb, ra) == (src, dst):
                    return e[3]
            return None
        check("a link keeps its direction (who mentions whom)", (weight(MY + "/plans/graph-renamed.md", MY + "/state.md") or 0) > 0 and weight(MY + "/state.md", MY + "/plans/graph-renamed.md") == 0 and (weight(MY + "/plans/graph-a.md", MY + "/plans/graph-hub.md") or 0) > 0,
              str(g["edges"][:8]))
        check("the threads are drawn with a direction", "e.dir" in h and "Mentioned by" in h)
        check("on a phone the detail panel opens as a strip with More", "panelFull" in h and '#panel.min' in h and '"More"' in h)
        check("labels take turns (rotation, fades, neighbourhood of a selection)", "updateLabels" in h and "slotCount" in h and "LDWELL" in h and "n.hub||n.i===hov" not in h)
        check("the search box folds and the panel shrinks on a larger screen too, remembered", 'id="fold"' in h and "#head.fold" in h and "togglePanel" in h and "myco-graph-" in h)
        check("depth: recent notes in front, a Depth button for the flat view, picking on projected places", 'id="depth"' in h and "depthTargets" in h and "function proj(" in h and "n.px-px" in h and 'pref("depth"' in h and "turnTo(pinch.ry" in h and "ev.deltaX" in h and "turnHome()" in h and "n.fz=" in h and "ev.button===2" in h and 'id="hint"' in h and "showHint()" in h and "function fitBar(" in h and "padding-right:196px" not in h and "Math.max(-.8" not in h)
        check("two fingers pinch to zoom, and a bud has its source's colour", "pinch" in h and "pointercancel" in h and "budRGB(e.dir>0?e.a:e.b)" in h)
        check("a missing reference is shown", gn is not None and gn.get("miss") == ["no-such-note.md"], str(gn))
        check("the history is replayed across a rename", gn is not None and gn["b"] < gn["l"] and len(g["commits"]) >= 3 and g["commits"][gn["b"]]["s"].startswith("Add a note for the graph test"), str((gn, [c["s"] for c in g["commits"]])))
        hubs = {n["rel"] for n in g["nodes"] if n["hub"]}
        live = sorted((n for n in g["nodes"] if not n["hist"] and n["in"] >= 2 and g["groups"][n["g"]]["id"] not in ("start", "docs")), key=lambda n: (-n["in"], -n["kb"], n["rel"]))
        check("hubs are the most-mentioned project notes", MY + "/plans/graph-hub.md" in hubs and hubs == {n["rel"] for n in live[:min(6, max(2, len(g["nodes"]) // 8))]} and not any(n["in"] < 2 for n in g["nodes"] if n["hub"]), str(sorted(hubs)))
        check("the entry and method notes are never hubs, however often they are mentioned", not any(n["hub"] and g["groups"][n["g"]]["id"] in ("start", "docs") for n in g["nodes"]) and any(n["in"] >= 2 and g["groups"][n["g"]]["id"] == "start" for n in g["nodes"]), str([(n["rel"], n["in"]) for n in g["nodes"] if n["in"] >= 2]))
        check("the timeline sits in the left column under the search panel, no mushrooms drawn", h.index('id="left"') < h.index('id="head"') < h.index('id="time"') < h.index('id="panel"') and "mushroom" not in h.lower())
        check("the page needs no network", not _re.search(r'(src|href)="https?:', h) and "<script src" not in h and h.count("</script>") == 6 and "%%" not in h)   # inline only: embed flags, theme, picker, data, theme colours, view
        node = shutil.which("node")
        if node:
            code = _re.search(r"<script>\n\(function.*?</script>", h, _re.S).group(0)[len("<script>\n"):-len("</script>")]
            write(os.path.join(tmp, "graph-check.js"), code)
            check("the script is valid JavaScript", run([node, "--check", os.path.join(tmp, "graph-check.js")], tmp)[0] == 0)
        git(proj, "rm", "-q", MY + "/plans/graph-renamed.md", *[MY + f"/plans/graph-{x}.md" for x in ("hub", "a", "b", "c")])
        run(NC + ["Remove the graph test note"], proj)
        shutil.rmtree(os.path.join(proj, MY, "map"), ignore_errors=True)
        check("the map folder is still gitignored and the repository clean", git(proj, "status", "--porcelain")[1].strip() == "", git(proj, "status", "--porcelain")[1])

        print("references: the map and the lint agree on what is missing")
        for label, notes_dir, conf_head in (("myco-notes layout", MY, "MYCO_DIR=myco-notes\n"), ("flat layout", "notes", "")):
            references_agree(tmp, kit, label, notes_dir, conf_head, graph_data)

        print("freshness header, resume, asof")
        import datetime as _dt
        today = _dt.date.today().isoformat()
        git(proj, "tag", "before-fresh")
        write(os.path.join(proj, MY, "plans", "fresh-old.md"), "---\nlast_confirmed: 2020-01-05\nreview_after: 2020-03-01   # re-check\nsupersedes: fresh-new.md, no-such-note.md\n---\n# Fresh old\nBody `state.md`.\n")
        write(os.path.join(proj, MY, "plans", "fresh-new.md"), "---\nlast_confirmed: 2099-01-01\nvalid_from: 2030-01-01\nvalid_until: 2020-02-01\n---\n# Fresh new\n")
        write(os.path.join(proj, MY, "plans", "fresh-bad.md"), "---\nlast_confirmed: 01/02/2020\n---\n# Fresh bad\n")
        write(os.path.join(proj, MY, "plans", "fresh-stale.md"), "---\nlast_confirmed: 2020-01-01\n---\n# Fresh stale\n")
        write(os.path.join(proj, MY, "plans", "fresh-ok.md"), f"---\nlast_confirmed: {today}\nreview_after: 2099-01-01\n---\n# Fresh ok\n")
        write(os.path.join(proj, MY, "plans", "session-2026-01-01-test.md"), "# Session test\nMerge status: pending, nothing merged yet\n")
        tr = os.path.join(proj, MY, "sync-tracker.md")
        write(tr, read(tr).replace("1. _(item; owner; waiting on)_", "1. Renew the demo certificate; owner: Tester; waiting on the vendor"))
        stf = os.path.join(proj, MY, "state.md")
        write(stf, read(stf).replace("- _(five to ten lines", "- Demo system runs on one host\n- _(five to ten lines", 1))
        rc, out = run(lint, proj)
        check("lint: a passed review_after is reported", "fresh-old.md:3 review date 2020-03-01 has passed" in out, out)
        check("lint: a header supersedes target that does not exist is reported, an existing one is not", "points to a missing note `no-such-note.md`" in out and "`fresh-new.md`" not in out, out)
        check("lint: future last_confirmed, reversed validity and a passed valid_until are reported", "last_confirmed 2099-01-01 is in the future" in out and "valid_from 2030-01-01 is after valid_until 2020-02-01" in out and "valid_until 2020-02-01 has passed" in out, out)
        check("lint: a malformed date is reported", "fresh-bad.md:2 header last_confirmed '01/02/2020' is not a date" in out, out)
        check("lint: an old last_confirmed without review_after is stale", "fresh-stale.md:2 last confirmed 2020-01-01" in out, out)
        check("lint: a current header raises nothing", not any("fresh-ok.md" in l and l.startswith(("WARN", "ERROR")) for l in out.splitlines()), out)
        rc, out = run(NC + ["Add freshness test notes and a handoff"], proj)
        check("the notes with headers commit", rc == 0, out)
        rc, out = run(L(proj, "resume", T), proj)
        check("resume: project, pending item, headline fact and the handoff", rc == 0 and "# Demo: resume," in out and "Renew the demo certificate" in out and "Demo system runs on one host" in out and "session-2026-01-01-test.md" in out and "Merge status: pending" in out, out)
        check("resume: notes past a review date are listed, current ones are not", "fresh-old.md`: review after 2020-03-01" in out and "fresh-ok.md" not in out, out)
        check("resume: the footer reports the budget and nothing left out", "budget 6000 characters; left out: 0 item(s)" in out, out)
        rc, out = run(L(proj, "resume", T) + ["--budget", "600"], proj)
        check("resume: a small budget is kept and the footer says what was left out", rc == 0 and len(out) <= 600 and "left out: 0" not in out and "## Repository" in out, f"{len(out)} chars\n{out}")
        rc, out = run(L(proj, "asof", T) + ["before-fresh", "state.md"], proj)
        check("asof: a note as it was at a tag", rc == 0 and "# Demo: master record" in out and "Demo system runs on one host" not in out, out)
        rc, out = run(L(proj, "asof", T) + ["HEAD", "plans/fresh-old.md"], proj)
        check("asof: a path inside the notes folder resolves", rc == 0 and "# Fresh old" in out, out)
        rc, out = run(L(proj, "asof", T) + ["before-fresh", "fresh-old.md"], proj)
        check("asof: a note that did not exist yet is reported", rc == 1 and "did not exist then" in out, out)
        rc, out = run(L(proj, "asof", T) + ["before-fresh", "--grep", "demo system"], proj)
        check("asof: --grep finds nothing before the change", rc == 1, out)
        rc, out = run(L(proj, "asof", T) + ["HEAD", "--grep", "demo system"], proj)
        check("asof: --grep finds it after the change, with file and line", rc == 0 and MY + "/state.md:" in out and "Demo system runs on one host" in out, out)
        rc, out = run(L(proj, "asof", T) + ["before-fresh", "--since"], proj)
        check("asof: --since lists what was added and changed", rc == 0 and "A  " + MY + "/plans/fresh-old.md" in out and "M  " + MY + "/state.md" in out and "Add freshness test notes" in out, out)
        rc, out = run(L(proj, "asof", T) + [today], proj)
        check("asof: a date gives the commit and the notes that existed", rc == 0 and "notes existed then" in out and MY + "/state.md" in out, out)
        rc, out = run(L(proj, "asof", T) + ["2001-01-01"], proj)
        check("asof: a date before the history says so", rc == 1 and "nothing was committed" in out, out)
        rc, out = run(L(proj, "asof", T) + ["--history", "fresh-old.md"], proj)
        check("asof: --history lists the commits of a note", rc == 0 and "Add freshness test notes" in out, out)
        rc, out = run([sys.executable, os.path.join(proj, MY, "tools", "build-notes-map.py")], proj)
        h, g = graph_data(proj, MY + "/map")
        fo = {n["rel"]: n for n in g["nodes"]}.get(MY + "/plans/fresh-old.md")
        fk = {n["rel"]: n for n in g["nodes"]}.get(MY + "/plans/fresh-ok.md")
        check("graph: a note past its review date wilts, a current one does not", fo is not None and fo.get("due", 0) >= 1 and fk is not None and fk.get("due", 0) == 0, str((fo, fk)))
        page = read(os.path.join(proj, MY, "map", "p", fo["id"] + ".html")) if fo else ""
        check("map page: the header is shown as a freshness line, not as text", "review after 2020-03-01" in page and "last_confirmed" not in page and "<h2" not in page.split("Fresh old")[0], page[:400])
        write(os.path.join(proj, MY, "router.md"), "---\nsummary: The router\narea: Network\n---\n# Router\n\nSee `switch.md`.\n")
        write(os.path.join(proj, MY, "switch.md"), "---\nsummary: The switch\narea: Network\n---\n# Switch\n\nSee `router.md`.\n")
        write(os.path.join(proj, MY, "cameras", "porch.md"), "---\nsummary: The porch camera\n---\n# Porch\n\nSee `router.md`.\n")
        write(os.path.join(proj, MY, "plans", "net-plan.md"), "---\nsummary: A plan\narea: Network\n---\n# Net plan\n\nSee `router.md`.\n")
        rc, out = run([sys.executable, os.path.join(proj, MY, "tools", "build-notes-map.py")], proj)
        h, g = graph_data(proj, MY + "/map")
        gname = lambda rel: g["groups"][{n["rel"]: n for n in g["nodes"]}[rel]["g"]]["name"]
        names = [x["name"] for x in g["groups"]]
        check("map: notes without a fixed role are grouped by their area, then by their subfolder; a plan keeps its role; areas come after Start here",
              gname(MY + "/router.md") == "Network" and gname(MY + "/switch.md") == "Network" and gname(MY + "/cameras/porch.md") == "cameras/"
              and gname(MY + "/plans/net-plan.md") != "Network" and names.index("Network") == names.index("Start here") + 1, str(names))
        mp = os.path.join(proj, MY, "map")
        pages = {"index": read(os.path.join(mp, "index.html")), "note page": read(os.path.join(mp, "p", sorted(os.listdir(os.path.join(mp, "p")))[0])),
                 "graph": read(os.path.join(mp, "graph.html"))}
        ids = ["light", "dark", "mycelium", "fruit", "matrix", "amber", "contrast", "deepsea", "paper"]
        bad = [k for k, v in pages.items() if not ('<select id="theme-pick">' in v and '<option value="auto">' in v
               and all(f'<option value="{i}">' in v and f':root[data-theme="{i}"]{{' in v for i in ids)
               and v.index("localStorage.getItem('myco-theme')") < v.index("</head>") and "myco-graph-theme" in v.split("</head>")[0]
               and "prefers-reduced-motion" in v and "<link" not in v.replace('<link rel="icon" href="data:,">', "") and "http" not in v.split("</head>")[0])]
        check("map: every page has the theme picker, the early-apply script in <head> and every theme's variables (self-contained)", not bad, str(bad))
        check("graph: every theme's node and group colours are in the page", all(f'"{i}":{{"dark"' in pages["graph"] for i in ids) and "%%" not in pages["graph"], pages["graph"][:300])
        rc, out = run(L(proj, "index", T), proj)
        check("index shows a note's area", f"`{MY}/router.md` [Network]: The router" in out, out)
        shutil.rmtree(os.path.join(proj, MY, "cameras"))
        for f in ("router.md", "switch.md", "plans/net-plan.md"):
            os.remove(os.path.join(proj, MY, *f.split("/")))
        git(proj, "reset", "-q", "--hard", "before-fresh")
        git(proj, "tag", "-d", "before-fresh")
        shutil.rmtree(os.path.join(proj, MY, "map"), ignore_errors=True)
        check("the repository is clean again", git(proj, "status", "--porcelain")[1].strip() == "", git(proj, "status", "--porcelain")[1])

        print("lint: data folders, history folders, size")
        write(os.path.join(proj, "files-input", "case.md"), "See `missing-case.md`. Follow-up after 2020-01-01.\napi_key = AbCdEfGhIjKlMnOpQrStUvWx12\n")
        write(os.path.join(proj, "files-input", "export.csv"), "a,b\n")
        write(os.path.join(proj, MY, "plans", "backlog.md"), "\nInput is `files-input/export.csv`.\n", "a")
        rc, out = run(lint, proj)
        check("data folders are not read as notes", "case.md" not in out and rc in (0, 1), out)
        check("a note may reference a file in a data folder", "export.csv" not in out, out)
        write(os.path.join(proj, MY, "archive", "old.md"), "# Old\nSee `gone-note.md`. Waiting, review-by 2020-01-01.\n")
        write(os.path.join(proj, MY, "logs", "effort.md"), "# Effort\nSee `gone-note.md`. Waiting, review-by 2020-01-01.\n")
        write(os.path.join(proj, MY, "live.md"), "# Live\nSee `gone-note.md`. Waiting, review-by 2020-01-01.\n")
        rc, out = run(lint, proj)
        check("archive and logs are not checked for references or dates", "archive/old.md" not in out and "logs/effort.md" not in out, out)
        check("the same text in a live note is flagged", "live.md:2 reference to missing note" in out and "live.md:2 follow-up date" in out, out)
        write(os.path.join(proj, MY, "archive", "leak.md"), "token = ABCDEFGHIJKLMNOPQRSTUVWXYZ123456\n")
        rc, out = run(lint, proj)
        check("secrets are still found in the archive", rc == 2 and "archive/leak.md" in out, out)
        os.remove(os.path.join(proj, MY, "archive", "leak.md"))
        write(os.path.join(proj, MY, "big.md"), "# Big\n" + ("line of text that makes a note large\n" * 4000))
        rc, out = run(lint, proj)
        check("a note over the size limit is flagged", "big.md:1" in out and "is large" in out, out)
        write(os.path.join(proj, "AGENTS.md"), "\n" + ("x" * 79 + "\n") * 300, "a")
        rc, out = run(lint, proj)
        check("AGENTS.md near the 32 KiB limit warns", "AGENTS.md:1" in out and "close to the 32 KiB" in out, out)
        write(os.path.join(proj, "AGENTS.md"), ("x" * 79 + "\n") * 120, "a")
        rc, out = run(lint, proj)
        check("AGENTS.md over 32 KiB warns that it is cut off", "over the 32 KiB" in out, out)
        for f in ("archive/old.md", "logs/effort.md", "live.md", "big.md"):
            os.remove(os.path.join(proj, MY, *f.split("/")))
        git(proj, "checkout", "-q", "--", "AGENTS.md", MY + "/plans/backlog.md")
        shutil.rmtree(os.path.join(proj, "files-input"))
        os.makedirs(os.path.join(proj, "files-input"))
        check("repository is clean after the lint scenarios", git(proj, "status", "--porcelain")[1].strip() == "")
        check("no __pycache__ was left by the tools or the launchers", not pycache_dirs(proj), str(pycache_dirs(proj)))

        print("new folders and loose files in the root (NEW_FOLDERS)")
        NC = L(proj, "notes-commit", T)
        conf_p = os.path.join(proj, ".myco-notes.conf")
        head0 = git(proj, "rev-parse", "HEAD")[1].strip()
        check("bootstrap writes NEW_FOLDERS=ask by default", "\nNEW_FOLDERS=ask\n" in read(conf_p))
        write(os.path.join(proj, "runbooks", "a.md"), "# Runbook\n")
        write(os.path.join(proj, "exports", "data.csv"), "a,b\n")
        write(os.path.join(proj, "loose-export.xlsx"), "x")
        write(os.path.join(proj, MY, "state.md"), "\n- a change next to new folders\n", "a")
        rc, out = run(NC + ["Change next to new folders"], proj)
        check("ask: stops with exit 3 and a report", rc == 3 and "runbooks/" in out and "exports/" in out and "loose-export.xlsx" in out and "ignoreall" in out and "suggestion:" in out, out)
        check("ask: nothing was committed or staged", git(proj, "rev-parse", "HEAD")[1].strip() == head0 and git(proj, "diff", "--cached", "--quiet")[0] == 0)
        check("ask: files already covered (data folders, the notes folder) are not listed", "files-input" not in out and MY + "/" not in out.split("Choices:")[0])
        rc, out = run(NC + ["--folder", "nosuch=add", "x"], proj)
        check("a name that is not new is refused", rc == 2 and "nosuch" in out, out)
        rc, out = run(NC + ["--folder", "runbooks=maybe", "x"], proj)
        check("a bad choice is refused", rc == 2 and "must be one of" in out, out)
        rc, out = run(NC + ["--folder", "runbooks=add", "x"], proj)
        check("a partial answer still stops", rc == 3 and "exports/" in out and "runbooks/" not in out.split("Choices:")[0], out)
        write(os.path.join(proj, "loose-note.md"), "# Loose\nSee `gone-note.md`.\n")
        rc, out = run(NC + ["--folder", "runbooks=add", "--folder", "exports=ignoreall", "--folder", "loose-export.xlsx=ignorelint", "--folder", "loose-note.md=ignorelint", "Decide the new items"], proj)
        tracked = git(proj, "ls-files")[1].split("\n")
        check("answers are applied and committed", rc == 0 and "Decide the new items" in out, out)
        check("add: tracked", "runbooks/a.md" in tracked)
        check("ignoreall: not tracked, in DATA_DIRS and .gitignore", not any(t.startswith("exports/") for t in tracked) and "exports" in _data_dirs(read(conf_p)) and git(proj, "check-ignore", "-q", "exports")[0] == 0)
        check("ignorelint on a loose file: tracked", "loose-export.xlsx" in tracked and "loose-note.md" in tracked)
        check("the change was committed together with the decision", MY + "/state.md" in git(proj, "show", "--stat", "--format=", "HEAD")[1].replace("\\", "/"))
        out = run(lint, proj)[1]
        check("ignorelint on a loose Markdown file: the lint skips it", "loose-note.md" not in out, out)
        check("add: the lint reads the new notes folder", "runbooks/a.md" in out or "notes-lint:" in out)
        write(os.path.join(proj, "later-dir", "x.md"), "# Later\nSee `gone-note.md`.\n")
        rc, out = run(NC + ["--folder", "later-dir=later", "Later test"], proj)
        check("later: nothing to commit, folder untracked, conf untouched", rc == 0 and "asked again" in out and not any(t.startswith("later-dir/") for t in git(proj, "ls-files")[1].split("\n")) and "later-dir" not in read(conf_p), out)
        rc, out = run(NC + ["Later test again"], proj)
        check("later: asked again next time", rc == 3 and "later-dir/" in out, out)
        rc, out = run(NC + ["--folder", "*=ignorelint", "Wildcard answer"], proj)
        check("NAME=* answers for everything and lint skips the folder", rc == 0 and "later-dir/x.md" in git(proj, "ls-files")[1] and "later-dir" in _data_dirs(read(conf_p)) and "later-dir" not in run(lint, proj)[1], out)
        c0 = read(conf_p)
        for mode in ("add", "ignorelint", "ignoreall"):
            write(conf_p, c0.replace("NEW_FOLDERS=ask", "NEW_FOLDERS=" + mode))
            write(os.path.join(proj, "auto-" + mode, "f.md"), "# f\n")
            rc, out = run(NC + [f"Automatic {mode}"], proj)
            t = git(proj, "ls-files", "auto-" + mode)[1].strip()
            data = "auto-" + mode in _data_dirs(read(conf_p))
            ig = git(proj, "check-ignore", "-q", "auto-" + mode)[0] == 0
            want = {"add": (True, False, False), "ignorelint": (True, True, False), "ignoreall": (False, True, True)}[mode]
            check(f"NEW_FOLDERS={mode}: no question, tracked/data/ignored = {want}", rc == 0 and "exit 3" not in out and (bool(t), data, ig) == want, out)
            write(conf_p, c0)
            git(proj, "commit", "-qam", "restore conf") if git(proj, "status", "--porcelain", ".myco-notes.conf")[1].strip() else None
        write(conf_p, c0.replace("NEW_FOLDERS=ask", "NEW_FOLDERS=sometimes"))
        write(os.path.join(proj, "bad-mode", "f.md"), "# f\n")
        rc, out = run(NC + ["Bad mode"], proj)
        check("an unknown NEW_FOLDERS value is refused", rc == 2 and "NEW_FOLDERS" in out, out)
        write(conf_p, c0)
        shutil.rmtree(os.path.join(proj, "bad-mode"))
        git(proj, "add", "-A")
        git(proj, "commit", "-qm", "settle the new-folder test")
        check("repository is clean after the new-folder scenarios", git(proj, "status", "--porcelain")[1].strip() == "", git(proj, "status", "--porcelain")[1])
        for d in ("runbooks", "exports", "later-dir", "auto-add", "auto-ignorelint", "auto-ignoreall"):
            shutil.rmtree(os.path.join(proj, d), ignore_errors=True)
        for f in ("loose-export.xlsx", "loose-note.md"):
            if os.path.exists(os.path.join(proj, f)):
                git(proj, "rm", "-q", "-f", f)
        for d in ("runbooks", "later-dir", "auto-add", "auto-ignorelint"):
            git(proj, "rm", "-r", "-q", "-f", "--ignore-unmatch", d)
        git(proj, "commit", "-qm", "remove the new-folder test items")
        write(conf_p, "\n".join(l for l in read(conf_p).split("\n") if not l.startswith("DATA_DIRS=")) + '\nDATA_DIRS="files-input files-output"\n')
        git(proj, "commit", "-qam", "reset data folders") if git(proj, "status", "--porcelain")[1].strip() else None

        print("mirror and restore drill")
        mirror = os.path.join(tmp, "mirror")
        conf = os.path.join(proj, ".myco-notes.conf")
        text = read(conf)
        text = "".join(f'MIRROR_TARGET="{mirror}"\n' if l.startswith("MIRROR_TARGET=") else l for l in text.splitlines(True))
        write(conf, text)
        run(L(proj, "notes-commit", T) + ["Configure mirror"], proj)
        rc, out = run(L(proj, "mirror-push", T), proj)
        check("mirror push to a local directory", rc == 0 and "mirror: synced" in out and os.path.isdir(os.path.join(mirror, ".git")), out)
        outside = os.path.join(tmp, "outside")
        os.makedirs(outside)
        write(os.path.join(outside, "keep.txt"), "sentinel\n")
        plans = os.path.join(mirror, MY, "plans")
        shutil.rmtree(plans)
        if WIN:   # a junction needs no special rights on Windows; the reviewer's case
            made = subprocess.run(["cmd", "/c", "mklink", "/J", plans, outside], capture_output=True).returncode == 0
        else:
            os.symlink(outside, plans)
            made = True
        rc, out = run(L(proj, "mirror-push", T) + ["--strict"], proj)
        check("a link or junction inside the mirror is replaced, never followed",
              made and rc == 0 and os.listdir(outside) == ["keep.txt"] and read(os.path.join(outside, "keep.txt")) == "sentinel\n"
              and os.path.isdir(plans) and not os.path.islink(plans), out)
        rc, out = run(L(proj, "restore-drill", T) + [mirror], proj)
        check("restore drill passes", rc == 0 and "fsck: OK" in out and "tracker present" in out, out)
        arch = os.path.join(tmp, "backup.zip")
        with zipfile.ZipFile(arch, "w") as z:
            for dp, _dn, fn in os.walk(mirror):
                for f in fn:
                    full = os.path.join(dp, f)
                    z.write(full, os.path.relpath(full, mirror))
        rc, out = run(L(proj, "restore-drill", T) + [arch], proj)
        check("restore drill from a zip archive", rc == 0 and "fsck: OK" in out, out)
        bare = os.path.join(tmp, "mirror.git")
        git(tmp, "init", "-q", "--bare", bare)
        text = "".join(f'MIRROR_TARGET="git:{bare}"\n' if l.startswith("MIRROR_TARGET=") else l for l in text.splitlines(True))
        write(conf, text)
        git(proj, "commit", "-qam", "git mirror target")
        rc, out = run(L(proj, "mirror-push", T), proj)
        check("mirror push to a git remote (git:URL)", rc == 0 and "main" in git(bare, "branch", "--list")[1], out)

        print("quick notes (inbox, capture, solo)")
        qn, qremote = os.path.join(tmp, "qn"), os.path.join(tmp, "qn-remote.git")
        git(tmp, "clone", "-q", proj, qn)
        git(tmp, "init", "-q", "--bare", qremote)
        git(qn, "remote", "set-url", "origin", qremote)
        rc, out = run(L(qn, "capture", T) + ["--title", "Seal order", "--tag", "parts", "--related", "runbook", "Order two spare seals."], qn)
        month = time.strftime("%Y-%m")
        inbox = os.path.join(qn, MY, "inbox", month + ".md")
        itext = read(inbox) if os.path.isfile(inbox) else ""
        check("capture writes one entry in this month's inbox", rc == 0 and "Seal order\nOrder two spare seals.\nTags: parts · Related: `runbook.md`" in itext and itext.count("\n## ") == 1, out + itext)
        write(os.path.join(qn, MY, "state.md"), "\nunrelated edit\n", "a")
        rc, out = run(L(qn, "capture", T) + ["--commit", "A second thought"], qn)
        files = git(qn, "show", "--name-only", "--format=%s", "HEAD")[1].split()
        check("capture --commit commits only the inbox file", rc == 0 and files[:2] == ["Inbox:", "A"] and files[-1] == MY + "/inbox/" + month + ".md" and MY + "/state.md" not in files, out + " ".join(files))
        git(qn, "checkout", "-q", "--", MY + "/state.md")
        rc, out = run([sys.executable, "-B", os.path.join(qn, *T.split("/"), "notes-lint.py")], qn)
        check("the lint treats the inbox as a record (no orphan or reference findings)", "inbox/" + month not in out, out)
        rc, out = run(L(qn, "resume", T), qn)
        check("resume counts unsorted quick notes", "inbox: 2 quick note(s)" in out, out)
        cq = os.path.join(qn, ".myco-notes.conf")
        write(cq, read(cq).replace("SOLO=0", "SOLO=1"))
        git(qn, "commit", "-qam", "solo")
        if not WIN:   # a fake GitHub CLI (FAKE_GH=noapi|fail|pass): solo must push, then merge only after passing checks
            fake = os.path.join(tmp, "fakebin")
            write(os.path.join(fake, "gh"), '#!/bin/sh\necho "fake gh $*"\ncase "$FAKE_GH:$2" in\n  noapi:*) echo "HTTP 403: GraphQL blocked" >&2; exit 1;;\n'
                  '  *:create|*:view) exit 0;;\n  fail:checks) printf "notes-check\\tfail\\t5s\\n"; exit 1;;\n  pass:checks) printf "notes-check\\tpass\\t5s\\n"; exit 0;;\n  pass:merge) exit 0;;\nesac\nexit 1\n')
            os.chmod(os.path.join(fake, "gh"), 0o755)
            res = {}
            for mode in ("noapi", "fail", "pass"):
                r = subprocess.run(L(qn, "capture", T) + ["--commit", "--pr", "Solo note " + mode], cwd=qn, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   env=dict(os.environ, FAKE_GH=mode, PATH=fake + os.pathsep + os.environ.get("PATH", "")))
                res[mode] = (r.returncode, r.stdout + r.stderr)
            check("solo: gh without access to GitHub is reported, nothing merged (exit 5)", res["noapi"][0] == 5 and "could not create or find" in res["noapi"][1] and "pr merge" not in res["noapi"][1], res["noapi"][1])
            check("solo: a failing check is not merged (exit 5, says why)", res["fail"][0] == 5 and "check failed; not merged" in res["fail"][1] and "pr merge" not in res["fail"][1], res["fail"][1])
            check("solo: passing checks are squash-merged and the branch deleted", res["pass"][0] == 0 and "fake gh pr merge main --squash --delete-branch" in res["pass"][1] and "squash-merged main" in res["pass"][1], res["pass"][1])
            check("solo: every note was pushed", "main" in git(qremote, "branch", "--list")[1])

        print("adopting existing notes (import into a new notes repository, adopt in place)")
        old = os.path.join(tmp, "old-notes")
        write(os.path.join(old, "recipes", "sourdough.md"), "# Sourdough\nFeed 1:1:1. See [bread](../Bread%20basics.md) and [[Prompting]].\n![[crumb.png]]\n")
        write(os.path.join(old, "Bread basics.md"), "---\ntags: [baking]\n---\n# Bread basics\nFlour, water.\n")
        write(os.path.join(old, "prompting.md"), "# Prompting\n- [[Sourdough|the starter]]\n- [[Nowhere]]\n")
        write(os.path.join(old, "img", "crumb.png"), "png")
        write(os.path.join(old, ".obsidian", "app.json"), "{}")
        write(os.path.join(old, "AGENTS.md"), "# Old agent file\nBe brief.\n")
        write(os.path.join(old, "keys.md"), "token ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789AB\n")
        before = sorted(os.path.relpath(os.path.join(dp, f), old) for dp, _dn, fn in os.walk(old) for f in fn)
        imp = os.path.join(tmp, "imported-repository")
        rc, out = run(L(kit, "bootstrap") + [imp, "--name", "Kitchen", "--owner", "Tester", "--import", old], tmp)
        base = MY + "/imported/old-notes/"
        tracked = git(imp, "ls-files")[1].split("\n")
        check("import: exit 4 and the file with a secret is listed, value hidden, not committed",
              rc == 4 and "keys.md:1" in out and "abcdefghij" not in out and base + "keys.md" not in tracked, out)
        check("import: notes copied as found and committed; app settings left out",
              base + "recipes/sourdough.md" in tracked and base + "Bread basics.md" in tracked and not any(".obsidian" in t for t in tracked)
              and "Import:" in git(imp, "log", "--format=%s")[1], "\n".join(tracked[:20]))
        check("import: the original folder is untouched",
              before == sorted(os.path.relpath(os.path.join(dp, f), old) for dp, _dn, fn in os.walk(old) for f in fn) and not os.path.isdir(os.path.join(old, ".git")))
        log = read(os.path.join(imp, MY, "logs", "import-old-notes.md")) if os.path.isfile(os.path.join(imp, MY, "logs", "import-old-notes.md")) else ""
        check("import: the import log has the inventory and one row per note", "5 notes" in log and "4 wiki links, 1 relative links, 1 pointing nowhere" in log
              and "| `" + base + "prompting.md` | Prompting | 1 | 2 | pending |" in log and "held: secret" in log and tmp not in log, log)
        os.remove(os.path.join(imp, *(base + "keys.md").split("/")))
        rc, out = run([sys.executable, "-B", os.path.join(imp, *T.split("/"), "notes-lint.py")], imp)
        check("import: the lint treats imported originals as a record", "imported/" not in out, out)

        ad = os.path.join(tmp, "vault")
        shutil.copytree(old, ad)
        os.remove(os.path.join(ad, "keys.md"))
        write(os.path.join(ad, ".gitignore"), "*.tmp\n")
        write(os.path.join(ad, "scratch.tmp"), "x")
        bdir = os.path.join(tmp, "backups")
        rc, out = run(L(kit, "bootstrap") + [ad, "--name", "Vault", "--owner", "Tester", "--adopt", "--backup-to", bdir], tmp)
        zips = [f for f in os.listdir(bdir)] if os.path.isdir(bdir) else []
        names = zipfile.ZipFile(os.path.join(bdir, zips[0])).namelist() if zips else []
        check("adopt: a verified zip backup of the whole folder is written outside it", rc == 0 and len(zips) == 1 and "vault/AGENTS.md" in names and "vault/.obsidian/app.json" in names, out)
        subjects = git(ad, "log", "--format=%s")[1].strip().split("\n")
        first = git(ad, "show", "--name-only", "--format=", "HEAD~1")[1].split("\n")
        check("adopt: the notes are committed as found first, then the repository is added", len(subjects) == 2 and subjects[1].startswith("Before Myco Notes")
              and "AGENTS.md" in first and "recipes/sourdough.md" in first and not any(f.startswith(MY) for f in first), "\n".join(subjects + first))
        check("adopt: notes stay at their paths; the old AGENTS.md is kept; .obsidian ignored; the owner's .gitignore still applies",
              os.path.isfile(os.path.join(ad, "recipes", "sourdough.md")) and not os.path.exists(os.path.join(ad, "AGENTS.pre-myco.md"))
              and "{{" not in read(os.path.join(ad, "AGENTS.md")) and ".obsidian/" in read(os.path.join(ad, ".gitignore")) and "*.tmp" in read(os.path.join(ad, ".gitignore"))
              and "scratch.tmp" not in git(ad, "ls-files")[1] and not git(ad, "status", "--porcelain")[1].strip(), git(ad, "status", "--porcelain")[1])
        entry = read(os.path.join(ad, "AGENTS.md"))
        check("adopt: the old AGENTS.md rules still apply, after the new entry point, as found",
              entry.startswith("# Vault: start here") and entry.rstrip().endswith("# Old agent file\nBe brief.")
              and "## Your project rules (kept from before Myco Notes)" in entry and "{{" not in entry
              and "Entry files: the rules of your earlier `AGENTS.md` still apply" in read(os.path.join(ad, MY, "logs", "import-vault.md")), entry[-600:])
        rc, out = run([sys.executable, "-B", os.path.join(ad, *T.split("/"), "notes-lint.py")], ad)
        check("lint: wiki links and relative links count as mentions; a link to nothing is reported",
              "link to missing note or file [[Nowhere]]" in out and "Bread basics.md:1 no other note" not in out and "sourdough.md:1 no other note" not in out
              and "crumb" not in out, out)
        rc, out = run([sys.executable, "-B", os.path.join(ad, *T.split("/"), "build-notes-map.py")], ad)
        page = read(os.path.join(ad, MY, "map", "p", "prompting.html")) if rc == 0 else ""
        check("map: wiki links become relations", "recipes-sourdough.html" in page, out)
        rc, out = run(L(kit, "bootstrap") + [ad, "--name", "Vault", "--adopt", "--no-backup"], tmp)
        check("adopt refuses a folder that is a notes repository already", rc == 1 and "already" in out, out)
        gv = os.path.join(tmp, "vault-git")   # a folder of notes that is already a git repository
        write(os.path.join(gv, "a.md"), "# A\n")
        git(tmp, "init", "-q", gv)
        git(gv, "add", "-A")
        git(gv, "commit", "-qm", "my notes")
        write(os.path.join(gv, "a.md"), "# A changed\n")
        rc, out = run(L(kit, "bootstrap") + [gv, "--name", "Vault", "--adopt", "--no-backup"], tmp)
        check("adopt refuses a repository with uncommitted changes, and changes nothing", rc == 1 and "uncommitted" in out and not os.path.isdir(os.path.join(gv, MY)), out)
        git(gv, "checkout", "-q", "--", ".")
        rc, out = run(L(kit, "bootstrap") + [gv, "--name", "Vault", "--adopt", "--backup-to", os.path.join(gv, "bk")], tmp)
        check("adopt refuses a backup inside the folder", rc == 1 and "outside" in out and not os.path.isdir(os.path.join(gv, "bk")), out)
        rc, out = run(L(kit, "bootstrap") + [gv, "--name", "Vault", "--adopt", "--no-backup"], tmp)
        check("adopt in an existing repository tags the last commit before-myco-notes and adds one commit",
              rc == 0 and "before-myco-notes" in git(gv, "tag")[1] and git(gv, "rev-list", "--count", "HEAD")[1].strip() == "2", out)
        write(os.path.join(gv, "sub", "n.md"), "# N\n")
        rc, out = run(L(kit, "bootstrap") + [os.path.join(gv, "sub"), "--name", "Vault", "--adopt", "--no-backup"], tmp)
        check("adopt refuses a folder inside another repository", rc == 1 and "inside another git repository" in out, out)
        cl = os.path.join(tmp, "claude-only")   # rules only in CLAUDE.md (and AGENTS.md linked to it where links work)
        write(os.path.join(cl, "CLAUDE.md"), "# My Claude rules\nRun the tests first. {{KEEP}}\n")
        write(os.path.join(cl, "n.md"), "# N\n")
        if not WIN:
            os.symlink("CLAUDE.md", os.path.join(cl, "AGENTS.md"))
        rc, out = run(L(kit, "bootstrap") + [cl, "--name", "Cl", "--adopt", "--no-backup"], tmp)
        agents, claude = read(os.path.join(cl, "AGENTS.md")), read(os.path.join(cl, "CLAUDE.md"))
        check("adopt: CLAUDE.md rules stay in effect once (after @AGENTS.md, or in AGENTS.md when it linked to them), placeholders untouched",
              rc == 0 and not os.path.islink(os.path.join(cl, "AGENTS.md")) and claude.startswith("@AGENTS.md\n")
              and (agents + claude).count("Run the tests first. {{KEEP}}") == 1 and agents.startswith("# Cl: start here")
              and not git(cl, "status", "--porcelain")[1].strip(), agents[-400:] + "\n---\n" + claude)
        sk = os.path.join(tmp, "secret-entry")   # an entry file with a secret is not merged: kept aside and held back
        write(os.path.join(sk, "AGENTS.md"), "# Rules\n" + "api_key = " + "AbCdEfGhIjKlMnOpQrStUvWx12\n")
        write(os.path.join(sk, "n.md"), "# N\n")
        rc, out = run(L(kit, "bootstrap") + [sk, "--name", "Sk", "--adopt", "--no-backup"], tmp)
        tracked = git(sk, "ls-files")[1].split("\n")
        check("adopt: an entry file with a secret is kept as AGENTS.pre-myco.md and not committed; the new AGENTS.md is",
              rc == 4 and "AGENTS.md" in tracked and "AGENTS.pre-myco.md" not in tracked and "AbCdEf" not in read(os.path.join(sk, "AGENTS.md"))
              and "AbCdEf" in read(os.path.join(sk, "AGENTS.pre-myco.md")), out + "\n".join(tracked))
        rc, out = run(L(kit, "bootstrap") + [os.path.join(tmp, "x"), "--name", "X", "--import", old, "--adopt"], tmp)
        check("--import and --adopt together are a usage error", rc == 2, out)

        print("team setup")
        clone = os.path.join(tmp, "clone")
        git(tmp, "clone", "-q", proj, clone)
        check("hooks path is not cloned", git(clone, "config", "core.hooksPath")[1].strip() == "")
        rc, out = run(L(clone, "setup-clone", T), clone)
        check("setup-clone activates the hook in a fresh clone", rc == 0 and git(clone, "config", "core.hooksPath")[1].strip() == T + "/hooks", out)
        cloud = os.path.join(tmp, "cloud")   # a clone nobody set up (an agent session in the cloud): notes-commit switches the hook on
        git(tmp, "clone", "-q", proj, cloud)
        write(os.path.join(cloud, MY, "secret-test.md"), "api_key = AbCdEfGhIjKlMnOpQrStUvWx12\n")
        rc, out = run(L(cloud, "notes-commit", T) + ["add a secret in a fresh clone"], cloud)
        check("notes-commit switches the hook on in a fresh clone and the secret is refused", rc != 0 and "switched on" in out and "possible secret" in out and git(cloud, "config", "core.hooksPath")[1].strip() == T + "/hooks", out)
        base = git(proj, "rev-parse", "HEAD")[1].strip()
        write(os.path.join(proj, MY, "plans", "backlog.md"), "- team test line\n", "a")
        rc, out = run(L(proj, "notes-commit", T) + ["--branch", "feat-a", "Team test change and why"], proj)
        check("notes-commit --branch creates the branch", rc == 0 and git(proj, "symbolic-ref", "--short", "HEAD")[1].strip() == "feat-a", out)
        rc, out = run(L(proj, "ci-check", T) + [base], proj)
        check("ci-check passes on a clean change", rc == 0 and "ci-check: passed" in out, out)
        write(os.path.join(proj, MY, "leak2.md"), "api_key = AbCdEfGhIjKlMnOpQrStUvWx12\n")
        git(proj, "switch", "-q", "-c", "feat-leak")
        git(proj, "add", "-A")
        git(proj, "commit", "-q", "--no-verify", "-m", "bypass the hook")
        rc, out = run(L(proj, "ci-check", T) + [base], proj)
        check("ci-check catches a secret committed with --no-verify", rc != 0 and "FAIL" in out, out)
        git(proj, "switch", "-q", "main")
        remote = os.path.join(tmp, "remote.git")
        git(tmp, "init", "-q", "--bare", remote)
        git(proj, "remote", "add", "origin", remote)
        write(os.path.join(proj, MY, "plans", "backlog.md"), "- push test line\n", "a")
        rc, out = run(L(proj, "notes-commit", T) + ["--branch", "feat-b", "--push", "Push test and why"], proj)
        check("notes-commit --push publishes the branch", "feat-b" in git(tmp, "ls-remote", "--heads", remote)[1], out)

        print("direct python call")
        rc, out = run([sys.executable, os.path.join(proj, MY, "tools", "notes_commit.py"), "--help"], proj)
        check("python <tools>/notes_commit.py --help", rc == 0 and "--branch" in out, out)

        print("flat layout still works (older repositories, --layout flat)")
        flat = os.path.join(tmp, "flat")
        rc, out = run(L(kit, "bootstrap") + [flat, "--name", "Old", "--tz", "UTC", "--layout", "flat", "--new-folders", "add"], tmp)
        check("flat bootstrap runs", rc == 0 and all(os.path.isdir(os.path.join(flat, d)) for d in ("notes", "tools", "docs")), out)
        check("flat hooks path is tools/hooks", git(flat, "config", "core.hooksPath")[1].strip() == "tools/hooks")
        write(os.path.join(flat, "notes", "state.md"), "\n- flat change\n", "a")
        rc, out = run(L(flat, "notes-commit") + ["Flat layout change and why"], flat)
        check("flat notes-commit works", rc == 0 and "Flat layout change" in out, out)
        check("bootstrap --new-folders writes the conf", "\nNEW_FOLDERS=add\n" in read(os.path.join(flat, ".myco-notes.conf")))
        write(os.path.join(flat, "reference", "list.txt"), "x\n")
        check("flat: NEW_FOLDERS=add commits a new root folder without asking", run(L(flat, "notes-commit") + ["Add a reference folder"], flat)[0] == 0 and "reference/list.txt" in git(flat, "ls-files")[1].replace("\\", "/"))
        rc, out = run([sys.executable, os.path.join(flat, "tools", "build-notes-map.py")], flat)
        check("flat map goes to notes-map", rc == 0 and os.path.exists(os.path.join(flat, "notes-map", "index.html")), out)
        shutil.rmtree(os.path.join(flat, "notes-map"))
        check("flat repository: no __pycache__", not pycache_dirs(flat), str(pycache_dirs(flat)))

        print("relocate: flat repository -> single folder (run from the kit, as an agent or user would)")
        write(os.path.join(flat, "notes", "state.md"), "\nSee `notes/plans/backlog.md` and `tools/notes-lint.py`. Release notes/changes stay.\n", "a")
        git(flat, "commit", "-qam", "reference paths")
        rc, out = run(L(kit, "relocate") + ["--root", flat], tmp)
        check("dry run changes nothing", rc == 0 and "dry run" in out and git(flat, "status", "--porcelain")[1].strip() == "" and os.path.isdir(os.path.join(flat, "notes")), out)
        write(os.path.join(flat, "dirty.md"), "x\n")
        git(flat, "add", "dirty.md")
        rc, out = run(L(kit, "relocate") + ["--root", flat, "--apply"], tmp)
        check("apply refuses a notes repository with uncommitted changes", rc != 0 and "uncommitted" in out and os.path.isdir(os.path.join(flat, "notes")), out)
        git(flat, "commit", "-qm", "dirty")
        rc, out = run(L(kit, "relocate") + ["--root", flat, "--apply"], tmp)
        check("apply moves the folders", rc == 0 and not os.path.exists(os.path.join(flat, "notes")) and not os.path.exists(os.path.join(flat, "tools")) and not os.path.exists(os.path.join(flat, "docs")) and os.path.isfile(os.path.join(flat, MY, "state.md")) and os.path.isfile(os.path.join(flat, MY, "tools", "notes_commit.py")), out)
        c = read(os.path.join(flat, ".myco-notes.conf"))
        check("conf and hooks path follow", "MYCO_DIR=myco-notes" in c and "TOOLS_DIR=myco-notes/tools" in c and git(flat, "config", "core.hooksPath")[1].strip() == T + "/hooks", c)
        st = read(os.path.join(flat, MY, "state.md"))
        check("path references are rewritten, prose is left alone", "`myco-notes/plans/backlog.md`" in st and "`myco-notes/tools/notes-lint.py`" in st and "Release notes/changes stay" in st, st[-300:])
        check("workflow and .gitignore follow", T + "/ci-check" in read(os.path.join(flat, ".github", "workflows", "notes-check.yml")) and MY + "/map/" in read(os.path.join(flat, ".gitignore")))
        write(os.path.join(flat, MY, "state.md"), "\n- after relocate\n", "a")
        rc, out = run(L(flat, "notes-commit", T) + ["Moved to the single folder layout"], flat)
        check("the moved repository commits with its own tools", rc == 0 and "Moved to the single folder layout" in out, out)
        rc, out = run([sys.executable, os.path.join(flat, MY, "tools", "notes-lint.py"), "--quiet"], flat)
        check("lint is clean after the move", rc == 0 and "0 warnings" in out, out)
        rc, out = run(L(kit, "relocate") + ["--root", flat, "--apply"], tmp)
        check("a second run says there is nothing to do", rc == 0 and "already uses" in out, out)

        print("relocate: rename the folder, and a notes repository with custom folder names")
        rc, out = run(L(kit, "relocate") + ["--root", flat, "--myco-dir", "project-notes", "--apply"], tmp)
        check("rename moves the whole folder", rc == 0 and os.path.isfile(os.path.join(flat, "project-notes", "state.md")) and not os.path.exists(os.path.join(flat, MY)), out)
        check("rename updates conf, hooks path and references", "MYCO_DIR=project-notes" in read(os.path.join(flat, ".myco-notes.conf")) and git(flat, "config", "core.hooksPath")[1].strip() == "project-notes/tools/hooks" and "project-notes/tools/ci-check" in read(os.path.join(flat, ".github", "workflows", "notes-check.yml")))
        custom = os.path.join(tmp, "custom")
        run(L(kit, "bootstrap") + [custom, "--name", "Custom", "--tz", "UTC", "--layout", "flat"], tmp)
        git(custom, "mv", "docs", "myco-docs")
        write(os.path.join(custom, "notes", "knowledge-base", "kb.md"), "# KB\n")
        c = read(os.path.join(custom, ".myco-notes.conf")).replace("DOCS_DIR=docs", "DOCS_DIR=myco-docs")
        write(os.path.join(custom, ".myco-notes.conf"), c)
        git(custom, "add", "-A")
        git(custom, "commit", "-qm", "custom names")
        rc, out = run(L(kit, "relocate") + ["--root", custom, "--apply"], tmp)
        check("a custom docs folder name and extra notes folders are kept", rc == 0 and os.path.isfile(os.path.join(custom, MY, "myco-docs", "METHODOLOGY.md")) and os.path.isfile(os.path.join(custom, MY, "knowledge-base", "kb.md")) and "DOCS_DIR=myco-notes/myco-docs" in read(os.path.join(custom, ".myco-notes.conf")), out)
        print("relocate: a notes repository that already has the layout gets its tools and docs refreshed from the kit")
        _kv = lambda text: re.search(r"(?m)^KIT_VERSION=(\S+)", text).group(1)
        ref = os.path.join(tmp, "refresh")
        run(L(kit, "bootstrap") + [ref, "--name", "Refresh", "--tz", "UTC"], tmp)
        os.remove(os.path.join(ref, MY, "tools", "notes_graph.py"))
        os.remove(os.path.join(ref, MY, "tools", "graph-template.html"))
        write(os.path.join(ref, MY, "tools", "notes_commit.py"), "# an older copy\n", "a")
        write(os.path.join(ref, MY, "docs", "TEAM.md"), "an older team guide\n")
        crlf = os.path.join(ref, MY, "tools", "_myco.py")
        write(crlf, read(crlf).replace("\n", "\r\n"))
        c = read(os.path.join(ref, ".myco-notes.conf"))
        write(os.path.join(ref, ".myco-notes.conf"), "".join(l for l in c.splitlines(True) if not l.startswith("NEW_FOLDERS")).replace("KIT_VERSION=" + _kv(c), "KIT_VERSION=0.42.0"))
        write(os.path.join(ref, "AGENTS.md"), "".join(l for l in read(os.path.join(ref, "AGENTS.md")).splitlines(True) if "exit code 3" not in l))
        git(ref, "add", "-A")
        git(ref, "commit", "-qm", "older tools")
        rc, out = run(L(kit, "relocate") + ["--root", ref], tmp)
        check("dry run lists the new and changed files and changes nothing", rc == 0 and "dry run" in out and "+ myco-notes/tools/notes_graph.py" in out and "~ myco-notes/tools/notes_commit.py" in out and "~ myco-notes/docs/TEAM.md" in out and git(ref, "status", "--porcelain")[1].strip() == "", out)
        check("a CRLF checkout of an unchanged file is not reported as changed", "_myco.py" not in out, out)
        check("an older repository is told about the wiki layout, to offer it and enable it only on a yes", "wiki layout" in out and "offer it" in out and "on a yes" in out, out)
        check("it tells what else to check (NEW_FOLDERS, the AGENTS.md rule)", "NEW_FOLDERS is not set" in out and "exit code 3" in out, out)
        write(os.path.join(ref, "dirty.md"), "x\n")
        git(ref, "add", "dirty.md")
        rc, out = run(L(kit, "relocate") + ["--root", ref, "--apply"], tmp)
        check("apply refuses a notes repository with uncommitted changes", rc != 0 and "uncommitted" in out, out)
        git(ref, "commit", "-qm", "dirty")
        rc, out = run(L(kit, "relocate") + ["--root", ref, "--apply"], tmp)
        check("apply copies the files", rc == 0 and os.path.isfile(os.path.join(ref, MY, "tools", "notes_graph.py")) and os.path.isfile(os.path.join(ref, MY, "tools", "graph-template.html")) and "an older copy" not in read(os.path.join(ref, MY, "tools", "notes_commit.py")) and "older team guide" not in read(os.path.join(ref, MY, "docs", "TEAM.md")), out)
        check("it leaves the conf, AGENTS.md, bootstrap and the notes alone", "NEW_FOLDERS" not in read(os.path.join(ref, ".myco-notes.conf")) and not os.path.exists(os.path.join(ref, MY, "tools", "bootstrap.py")) and "exit code 3" not in read(os.path.join(ref, "AGENTS.md")))
        rc, out = run(L(kit, "relocate") + ["--root", ref], tmp)
        check("a second run finds nothing to refresh, and no longer mentions the wiki layout", rc == 0 and "nothing to refresh" in out and "wiki layout" not in out, out)
        rc, out = run([sys.executable, os.path.join(ref, MY, "tools", "relocate.py"), "--root", ref], ref)
        check("from the project's own tools it says there is no newer kit", rc == 0 and "no newer kit" in out, out)
        rc, out = run([sys.executable, os.path.join(ref, MY, "tools", "build-notes-map.py")], ref)
        check("the refreshed tools build the map with the graph", rc == 0 and os.path.isfile(os.path.join(ref, MY, "map", "graph.html")), out)
        rc, out = run(L(kit, "relocate") + ["--root", tmp], tmp)
        check("it refuses a folder that is not a notes project", rc != 0 and ".myco-notes.conf" in out, out)

        print("0.44.0: reviews have a folder of their own; review files kept in plans/ are moved on a yes")
        rvp = os.path.join(tmp, "revproj")
        run(L(kit, "bootstrap") + [rvp, "--name", "Revs", "--owner", "Tester", "--tz", "UTC"], tmp)
        check("bootstrap makes the reviews folder with a readme that has a summary", "summary:" in read(os.path.join(rvp, MY, "reviews", "README.md")))
        for n in ("alpha", "beta"):
            write(os.path.join(rvp, MY, n + ".md"), f"---\nsummary: {n}\n---\n# {n}\n\nSee the review in `{MY}/plans/review-2026-01-02.md`, and (plans/review-2026-01-01.md).\n" if n == "alpha" else f"---\nsummary: {n}\n---\n# {n}\n")
        write(os.path.join(rvp, MY, "logs", "old.md"), f"---\nsummary: an old log\n---\n# Old\nThe first review was `{MY}/plans/review-2026-01-01.md`.\n")
        write(os.path.join(rvp, MY, "plans", "review-2026-01-01.md"), "---\nsummary: First review\nscope: full\nopen: none\n---\n# Review\n\n## 1. x\nStatus: applied 2026-01-01\n")
        git(rvp, "add", "-A"); git(rvp, "commit", "-qm", "Notes and a first review in plans/")
        write(os.path.join(rvp, MY, "plans", "review-2026-01-02.md"), "---\nsummary: Second review, one proposal waiting\nscope: full\nopen: 1\n---\n# Review\n\n## 1. y\nStatus: proposed\n")
        git(rvp, "add", "-A"); git(rvp, "commit", "-qm", "A second review, waiting")
        write(os.path.join(rvp, MY, "beta.md"), "\nAn ordinary edit after the last review.\n", "a")
        git(rvp, "add", "-A"); git(rvp, "commit", "-qm", "Edit beta")
        write(os.path.join(rvp, ".myco-notes.conf"), read(os.path.join(rvp, ".myco-notes.conf")).replace("FORMAT_VERSION=1.2", "FORMAT_VERSION=1.1"))
        git(rvp, "add", "-A"); git(rvp, "commit", "-qm", "Format 1.1")
        rc, out = run(L(rvp, "index", T) + ["--review-scope"], rvp)
        base_before = re.search(r"commit ([0-9a-f]+)\)", out)
        check("review files in plans/ still count: scope starts after the newest one", base_before is not None and "beta.md" in out and "alpha.md" not in out.split("## Changed")[-1] and f"{MY}/reviews/review-YYYY-MM-DD.md" in out, out)
        check("scope output says where a new review goes and offers the move once", "still sit in" in out and "--move-reviews" in out, out)
        rc, out = run(L(rvp, "resume", T) + ["--today", "2026-11-25"], rvp)
        check("resume lists the waiting review in plans/", f"{MY}/plans/review-2026-01-02.md" in out and "waiting for the owner" in out, out)
        rc, out = run(L(kit, "relocate") + ["--root", rvp], tmp)
        check("a refresh from the kit tells the agent to offer the move of the review files, and only on a yes", "0.44.0" in out and "--move-reviews" in out and "only on a yes" in out or "only on a yes" in out and "--move-reviews" in out, out)
        rc, out = run(L(kit, "relocate") + ["--root", rvp, "--move-reviews"], tmp)
        check("move-reviews dry run lists the renames and the path rewrites, and changes nothing",
              rc == 0 and "dry run" in out and "plans/review-2026-01-01.md -> " in out and f"{MY}/reviews/review-2026-01-02.md" in out and "path references to rewrite: 2 in 1 files" in out
              and "FORMAT_VERSION 1.1 -> 1.2" in out and git(rvp, "status", "--porcelain")[1].strip() == "" and os.path.isfile(os.path.join(rvp, MY, "plans", "review-2026-01-01.md")), out)
        write(os.path.join(rvp, MY, "reviews", "review-2026-01-01.md"), "---\nsummary: same name\nopen: none\n---\n# x\n")
        rc, out = run(L(kit, "relocate") + ["--root", rvp, "--move-reviews"], tmp)
        check("move-reviews refuses when a review of the same name is already in reviews/", rc != 0 and "already exist" in out, out)
        os.remove(os.path.join(rvp, MY, "reviews", "review-2026-01-01.md"))
        rc, out = run(L(kit, "relocate") + ["--root", rvp, "--move-reviews", "--apply"], tmp)
        check("move-reviews --apply moves the files with git mv and leaves plans/ without reviews",
              rc == 0 and os.path.isfile(os.path.join(rvp, MY, "reviews", "review-2026-01-02.md")) and not os.path.exists(os.path.join(rvp, MY, "plans", "review-2026-01-01.md"))
              and "R " in git(rvp, "status", "--porcelain")[1], out)
        check("it rewrites the paths in the notes, not in a record", "reviews/review-2026-01-02.md" in read(os.path.join(rvp, MY, "alpha.md")) and "plans/review" not in read(os.path.join(rvp, MY, "alpha.md"))
              and "plans/review-2026-01-01.md" in read(os.path.join(rvp, MY, "logs", "old.md")), read(os.path.join(rvp, MY, "alpha.md")))
        check("it records format 1.2 in the conf", "FORMAT_VERSION=1.2" in read(os.path.join(rvp, ".myco-notes.conf")))
        check("it tells to propose the AGENTS.md line, not to edit it", "propose" in out and "AGENTS.md" in out, out)
        git(rvp, "add", "-A"); git(rvp, "commit", "-qm", "Move the review files")
        rc, out = run(L(rvp, "index", T) + ["--review-scope"], rvp)
        base_after = re.search(r"commit ([0-9a-f]+)\)", out)
        check("after the move the scope still starts after the newest review (its last content change), not after the move commit; only the rewritten notes are added",
              base_before and base_after and base_before.group(1) == base_after.group(1) and f"since {MY}/reviews/review-2026-01-02.md" in out and "beta.md" in out and "still sit in" not in out, out)
        rc, out = run(L(rvp, "resume", T) + ["--today", "2026-11-25"], rvp)
        check("resume lists the waiting review at its new place", f"{MY}/reviews/review-2026-01-02.md" in out, out)
        rc, out = run([sys.executable, "-B", os.path.join(rvp, *T.split("/"), "notes-lint.py"), "--root", rvp], rvp)
        check("the lint finds no broken reference after the move", "missing note" not in out and "ERROR" not in out, out)
        write(os.path.join(rvp, MY, "reviews", "review-2026-01-03.md"), "---\nsummary: Third\nscope: full\nopen: none\n---\n# Review\n\n## 1. z\nStatus: proposed\n")
        rc, out = run([sys.executable, "-B", os.path.join(rvp, *T.split("/"), "notes-lint.py"), "--root", rvp], rvp)
        check("the lint checks the open line of a review in reviews/ too", "review-2026-01-03.md" in out and "open" in out.split("review-2026-01-03.md", 1)[1].split("\n")[0], out)
        rc, out = run(L(kit, "relocate") + ["--root", rvp, "--move-reviews"], tmp)
        check("a second move-reviews finds nothing to move", rc == 0 and "nothing to move" in out, out)
        rc, out = run([sys.executable, os.path.join(rvp, MY, "tools", "build-notes-map.py")], rvp)
        check("the map has a group for the reviews", rc == 0 and "Reviews of the notes" in read(os.path.join(rvp, MY, "map", "index.html")), out)

        if not PLATFORM:   # the content checks (summaries, review scope, sources, secret rules, search, the public graph): the same
                           # on every platform, so CI runs them on Linux only; --platform skips them (Windows and macOS)
            print("summaries, the note index, the sync-log format and review proposals")
            sp = os.path.join(tmp, "sumproj")
            rc, out = run(L(kit, "bootstrap") + [sp, "--name", "Sums", "--owner", "Tester", "--tz", "UTC"], tmp)
            slint = [sys.executable, "-B", os.path.join(sp, *T.split("/"), "notes-lint.py")]
            rc, out = run(slint, sp)
            check("a new notes repository: the starter notes have summaries and the first sync-log line has the new form", "without a one-line summary" not in out and "sync-log" not in out, out)
            rc, out = run(L(sp, "index", T), sp)
            check("index lists a starter note with its summary", rc == 0 and "# sumproj: note index" in out and f"`{MY}/state.md`: Master record: what Sums is" in out and "0 without a summary" in out, out)
            write(os.path.join(sp, MY, "nas.md"), "# NAS\n\nThe [[state|master]] record names it. Second sentence.\n")
            write(os.path.join(sp, MY, "long.md"), "---\nsummary: " + "x" * 210 + "\n---\n# Long\n")
            write(os.path.join(sp, MY, "hash.md"), "---\nsummary: Tools for C# and issue #12  # kept\n---\n# Hash\n")
            rc, out = run(L(sp, "index", T), sp)
            check("index marks a first sentence instead of a summary and keeps ' #' in a summary", f"`{MY}/nas.md`: (first line) The master record names it." in out and "Tools for C# and issue #12  # kept" in out, out)
            rc, out = run(L(sp, "index", T) + ["--missing"], sp)
            check("index --missing lists only the notes without a summary", rc == 0 and "1 of" in out and "nas.md" in out and "hash.md" not in out, out)
            rc, out = run(slint, sp)
            check("lint: one info line for notes without a summary, a warning for a long one", "1 note(s) without a one-line summary" in out and "long.md:2 summary is 210 characters" in out, out)
            tr = os.path.join(sp, MY, "sync-tracker.md")
            write(tr, read(tr).replace("## Sync log (newest first)\n", "## Sync log (newest first)\n- 2026-11-12: an old-style line\n"))
            rc, out = run(slint, sp)
            check("lint: a newest sync-log line in an old form is reported", "newest sync-log line is not in the form" in out, out)
            write(tr, read(tr).replace("- 2026-11-12: an old-style line\n", "- **2026-11-12 review (10:00, test):** applied 1\n- 2026-11-11: older lines may differ\n"))
            rc, out = run(slint, sp)
            check("lint: the new form passes and older lines are not checked", "sync-log" not in out, out)
            write(os.path.join(sp, MY, "plans", "review-2026-11-12.md"), "---\nsummary: Review of 2026-11-12\nopen: 2, 3\n---\n# Review 2026-11-12\n\n## 1. Fix one\nKind: gap\nStatus: applied 2026-11-12\n\n## 2. Fix two\nKind: contradiction\nStatus: proposed\n\n## 3. Fix three\nKind: lint\nStatus: proposed (revised 2026-11-12)\n\n## 4. Fix four\nStatus: declined 2026-11-12: not needed\n")
            rc, out = run(L(sp, "resume", T), sp)
            check("resume lists the review proposals still waiting, not applied or declined ones", "## Waiting for the owner (review proposals)" in out and "2 proposal(s) waiting for the owner's answer (2, 3)" in out, out)
            check("resume says how many notes have no summary", "summaries: 1 of" in out, out)
            rc, out = run(slint, sp)
            check("lint: a review file whose open line matches its Status lines raises nothing", not any("review-2026-11-12.md" in l and l.startswith("WARN") for l in out.splitlines()), out)
            rv = os.path.join(sp, MY, "plans", "review-2026-11-12.md")
            write(rv, read(rv).replace("Status: proposed\n", "Status: applied 2026-11-12\n"))
            rc, out = run(slint, sp)
            check("lint: an open line that fell behind the Status lines is reported", "header says open: 2, 3 but the Status lines say 3" in out, out)
            write(rv, read(rv).replace("open: 2, 3\n", ""))
            rc, out = run(slint, sp)
            check("lint: a review file without an open line is reported with the line to add", "review file has no 'open:' line in its header: add 'open: 3'" in out, out)
            write(rv, read(rv).replace("summary: Review of 2026-11-12\n", "summary: Review of 2026-11-12\nopen: 3\n").replace("Kind: lint\n", "Kind: lint\n```\nnew note `not-yet.md`\n```\n"))
            rc, out = run(slint, sp)
            check("lint: a fixed open line passes and a new note's name inside a code block is not a missing reference", not any("review-2026-11-12.md" in l and l.startswith("WARN") for l in out.splitlines()), out)
            write(rv, read(rv).replace("new note `not-yet.md`\n", "new note `not-yet.md`\nsummary: " + "y" * 205 + "\n"))
            rc, out = run(slint, sp)
            check("lint: a proposed summary over 200 characters in a review file is reported", "review-2026-11-12.md:" in out and "proposed summary is 205 characters" in out, out)

            print("review scope: changed notes and their links, or a full review")
            rp = os.path.join(tmp, "scopeproj")
            run(L(kit, "bootstrap") + [rp, "--name", "Scope", "--owner", "Tester", "--tz", "UTC"], tmp)
            for n, body in (("alpha", "Alpha."), ("beta", "Beta."), ("gamma", "Gamma."), ("delta", "Delta names `alpha.md`.")):
                write(os.path.join(rp, MY, n + ".md"), f"---\nsummary: {n}\n---\n# {n}\n\n{body}\n")
            run([sys.executable, "-B", os.path.join(rp, *T.split("/"), "notes_commit.py"), "Add four notes"], rp)
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: full when there is no earlier review", rc == 0 and "# Review scope: full (no earlier review file)" in out, out)
            write(os.path.join(rp, MY, "plans", "review-2026-01-01.md"), "---\nsummary: First review\nscope: full\nopen: none\n---\n# Review\n\n## 1. x\nStatus: applied 2026-01-01\n")
            run([sys.executable, "-B", os.path.join(rp, *T.split("/"), "notes_commit.py"), "Review"], rp)
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: nothing changed since the last review", "Nothing changed in the notes since the last review" in out, out)
            write(os.path.join(rp, MY, "gamma.md"), "\nFixed by the review.\n", "a")
            rvf = os.path.join(rp, MY, "plans", "review-2026-01-01.md")
            write(rvf, read(rvf).replace("summary: First review", "summary: First review, fix applied"))
            run([sys.executable, "-B", os.path.join(rp, *T.split("/"), "notes_commit.py"), "Apply the review"], rp)
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: the fixes a review applied are not read again by the next one", "Nothing changed in the notes since the last review" in out and "gamma.md" not in out, out)
            write(os.path.join(rp, MY, "gamma.md"), "\nAn ordinary edit.\n", "a")
            run([sys.executable, "-B", os.path.join(rp, *T.split("/"), "notes_commit.py"), "Edit gamma"], rp)
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: an edit after the review is listed, with the rule for a review that finds nothing", f"`{MY}/gamma.md`" in out and "Finding nothing still means a short review file" in out, out)
            write(os.path.join(rp, MY, "plans", "review-2026-01-02.md"), "---\nsummary: Second review: read gamma.md, nothing to propose\nscope: changed since abc1234\nopen: none\n---\n# Review\n\nRead `gamma.md`; nothing to propose.\n")
            run([sys.executable, "-B", os.path.join(rp, *T.split("/"), "notes_commit.py"), "Review: nothing to propose"], rp)
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: a committed review that found nothing moves the start, so the same edit is not read again", "Nothing changed in the notes since the last review" in out, out)
            NCr = [sys.executable, "-B", os.path.join(rp, *T.split("/"), "notes_commit.py")]
            os.remove(os.path.join(rp, MY, "getting-started.md"))   # a repository made before the owner's page existed
            cf = os.path.join(rp, ".myco-notes.conf")
            cur = read(cf)
            write(cf, re.sub(r"(?m)^KIT_VERSION=.*$", "KIT_VERSION=0.20.0", cur))
            write(os.path.join(rp, "AGENTS.md"), read(os.path.join(rp, "AGENTS.md")).replace(f"`{MY}/getting-started.md`", "the owner's notes"))
            run(NCr + ["An older repository"], rp)
            write(os.path.join(rp, MY, "plans", "review-2026-01-03.md"), "---\nsummary: Third review: nothing to propose\nscope: full\nopen: none\n---\n# Review\n\nNothing to propose.\n")
            run(NCr + ["Review: nothing to propose"], rp)
            write(cf, cur)
            run(NCr + ["Kit updated"], rp)
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: after a kit update the starter notes added since are offered once, as upgrade proposals",
                  f"the kit added `{MY}/getting-started.md` in 0.21.0" in out and "only on a yes" in out and "sources/README.md" not in out, out)
            rc, out = run(L(rp, "index", T) + ["--review-scope", "--full"], rp)
            check("review scope: a full review offers the missing starter note too", f"`{MY}/getting-started.md`" in out and "upgrade" in out, out)
            write(os.path.join(rp, MY, "plans", "review-2026-01-04.md"), "---\nsummary: Fourth review: owner's page declined\nscope: full\nopen: none\n---\n# Review\n\n## 1. Owner's page\nStatus: declined 2026-01-04: not wanted\n")
            run(NCr + ["Review: owner's page declined"], rp)

            print("sources: ingest, citations, changed copies")
            sq = os.path.join(tmp, "srcproj")
            run(L(kit, "bootstrap") + [sq, "--name", "Src", "--owner", "Tester", "--tz", "UTC"], tmp)
            NCq = [sys.executable, "-B", os.path.join(sq, *T.split("/"), "notes_commit.py")]
            lintq = [sys.executable, "-B", os.path.join(sq, *T.split("/"), "notes-lint.py")]
            check("the starter notes has a sources folder", os.path.isfile(os.path.join(sq, MY, "sources", "README.md")))
            ing = L(sq, "ingest", T)
            man = "Relay board manual\n\nThe relay board keeps time for 72 hours without power.\n"
            rc, out = run(ing + ["--url", "https://example.invalid/relay", "--title", "Relay board manual", "--summary", "The relay board manual: timing, power, wiring", "--kind", "manual", "--date", "2026-03-02", "--commit"], sq, man)
            sf = os.path.join(sq, MY, "sources", "2026-03-02-relay-board-manual.md")
            st = read(sf) if os.path.isfile(sf) else ""
            last = git(sq, "show", "--name-only", "--format=%s", "HEAD")[1]
            check("ingest saves the source with its header and commits only that file", rc == 0 and "source_url: https://example.invalid/relay" in st and "retrieved: 2026-03-02" in st and "kind: manual" in st and "sha256: " in st and "72 hours" in st and last.startswith("Source: Relay board manual") and last.strip().endswith("2026-03-02-relay-board-manual.md"), out + last)
            rc, out = run(ing + ["--url", "https://example.invalid/relay", "--title", "Relay board manual", "--summary", "s", "--date", "2026-03-05"], sq, man)
            check("ingest: the same URL with the same content writes nothing", rc == 0 and "unchanged" in out and len(os.listdir(os.path.join(sq, MY, "sources"))) == 2, out)
            rc, out = run(ing + ["--url", "https://example.invalid/leak", "--title", "Leak", "--summary", "s"], sq, "text\n" + "-----BEGIN " + "OPENSSH PRIVATE KEY-----\n")
            check("ingest refuses a text with a secret-looking string and names the line, not the value", rc == 4 and "line(s) 2" in out and not os.path.exists(os.path.join(sq, MY, "sources", "leak.md")), out)
            rc, out = run(ing + ["--title", "No origin", "--summary", "s"], sq, "x")
            check("ingest: --url or --original is required", rc == 2, out)
            write(os.path.join(sq, MY, "relay.md"), "---\nsummary: The relay board\nsources: 2026-03-02-relay-board-manual.md\n---\n# Relay\n\nKeeps time for 72 hours without power, per `2026-03-02-relay-board-manual.md`. See `state.md`.\n")
            write(os.path.join(sq, MY, "pump.md"), "---\nsummary: The pump\nsources: 2026-01-01-no-such-source.md\n---\n# Pump\n\nSee `relay.md`.\n")
            rc, out = run(lintq, sq)
            check("lint: a cited source counts, a missing one is reported, the source itself is a record", "header sources points to a missing source `2026-01-01-no-such-source.md`" in out and "relay.md:" not in "\n".join(l for l in out.splitlines() if l.startswith("WARN")) and "relay-board-manual.md:1 no other note" not in out, out)
            os.remove(os.path.join(sq, MY, "pump.md"))
            run(NCq + ["Relay note"], sq)
            write(os.path.join(sq, MY, "plans", "review-2026-03-03.md"), "---\nsummary: Review\nscope: full\nopen: none\n---\n# Review\n\nNothing to propose.\n")
            run(NCq + ["Review: nothing to propose"], sq)
            rc, out = run(ing + ["--url", "https://example.invalid/relay", "--title", "Relay board manual", "--summary", "The relay board manual, revised", "--kind", "manual", "--date", "2026-04-01", "--commit"], sq, man.replace("72 hours", "48 hours"))
            nf = os.path.join(sq, MY, "sources", "2026-04-01-relay-board-manual.md")
            check("ingest: changed content gives a new copy that supersedes the old one and names the citing notes", rc == 0 and os.path.isfile(nf) and "supersedes: 2026-03-02-relay-board-manual.md" in read(nf) and f"`{MY}/relay.md`" in out, out)
            rc, out = run(L(sq, "index", T) + ["--review-scope"], sq)
            check("review scope: a changed source lists the notes citing the old copy", "source `2026-04-01-relay-board-manual.md` replaces `2026-03-02-relay-board-manual.md`" in out and f"`{MY}/relay.md`" in out, out)
            rc, out = run(ing + ["--list"], sq)
            check("ingest --list: every source, the superseded one marked, and who cites it", rc == 0 and "# Sources (2)" in out and "2026-03-02-relay-board-manual.md` (superseded)" in out and f"cited by: `{MY}/relay.md`" in out, out)
            write(os.path.join(sq, MY, "relay.md"), "\nA note edit after the source came in.\n", "a")
            run(NCq + ["Edit relay"], sq)
            write(os.path.join(sq, MY, "plans", "review-2026-04-01-relay.md"), "---\nsummary: Ingest of the new manual\nscope: source 2026-04-01-relay-board-manual.md\nopen: none\n---\n# Review\n\nPer `2026-04-01-relay-board-manual.md`: nothing applies.\n")
            run(NCq + ["Review of one source"], sq)
            rc, out = run(L(sq, "index", T) + ["--review-scope"], sq)
            check("review scope: a review of one source does not hide note edits made before it, and marks that source as taken in",
                  f"`{MY}/relay.md`" in out and "2026-04-01-relay-board-manual.md` replaces" not in out and "new source" not in out, out)
            rc, out = run(ing + ["--list"], sq)
            check("ingest --list: review files are not counted as notes citing a source", "review-2026-04-01-relay.md" not in out, out)
            rc, out = run(ing + ["--url", "https://example.invalid/umlaut", "--title", "Umlaut", "--summary", "s", "--date", "2026-04-02"], sq, "Temperatur über 30 °C → Lüften\n")
            uf = os.path.join(sq, MY, "sources", "2026-04-02-umlaut.md")
            check("ingest keeps non-ASCII text intact (read as UTF-8 on every system)", rc == 0 and "Temperatur über 30 °C → Lüften" in read(uf), out)
            rc, out = run(ing + ["--url", "https://example.invalid/big", "--title", "Big", "--summary", "s", "--date", "2026-04-03"], sq, ("a" * 99 + "\n") * 2500)
            check("ingest warns about a large text and still saves it", rc == 0 and "warning: the text is 244 KB" in out and os.path.isfile(os.path.join(sq, MY, "sources", "2026-04-03-big.md")), out)
            rc, out = run(lintq, sq)
            check("lint: sources saved by ingest match their checksum", "sha256" not in out, out)
            st_umlaut = read(uf)
            write(uf, st_umlaut.replace("30 °C", "35 °C"))
            rc, out = run(lintq, sq)
            check("lint: a source edited after saving no longer matches its sha256", "2026-04-02-umlaut.md:" in out and "no longer matches its sha256" in out, out)
            write(uf, st_umlaut)
            write(os.path.join(sq, MY, "bundle.md"), "---\nsummary: Bundles\n---\n# Bundles\n\nRead `README.md` first; then `sources/README.md`. See `relay.md`.\n")
            rc, out = run(lintq, sq)
            warns = "\n".join(l for l in out.splitlines() if l.startswith("WARN"))
            check("lint: a bare name that several files share is ambiguous; with its folder it is not", "bundle.md:" in warns and "`README.md` is ambiguous" in warns and "`sources/README.md` is ambiguous" not in warns, out)
            os.remove(os.path.join(sq, MY, "bundle.md"))
            cpq = os.path.join(sq, ".myco-notes.conf")
            check("bootstrap records the format version", re.search(r"(?m)^FORMAT_VERSION=1\.2$", read(cpq)) is not None, read(cpq))
            write(cpq, re.sub(r"(?m)^FORMAT_VERSION=.*\n", "", read(cpq)))
            git(sq, "add", "-A"); git(sq, "commit", "-qm", "Sources and a notes repository without FORMAT_VERSION")
            rc, out = run(L(kit, "relocate") + ["--root", sq, "--apply"], sq)
            cq = read(cpq)
            check("relocate adds FORMAT_VERSION when it is missing", rc == 0 and re.search(r"(?m)^FORMAT_VERSION=1\.2$", cq) is not None, out)
            write(cpq, cq.replace("FORMAT_VERSION=1.2", "FORMAT_VERSION=2.0"))
            git(sq, "add", "-A"); git(sq, "commit", "-qm", "Format 2.0")
            run(L(kit, "relocate") + ["--root", sq, "--apply"], sq)
            check("relocate keeps a format version the repository already states", "FORMAT_VERSION=2.0" in read(cpq), read(cpq))
            import datetime as _dt2
            rc, out = run(ing + ["--url", "https://example.invalid/today", "--title", "Today", "--summary", "s"], sq, "today\n")
            check("ingest dates a source by the notes' time zone (TIMEZONE=UTC here)", f"sources/{_dt2.datetime.now(_dt2.timezone.utc).strftime('%Y-%m-%d')}-today.md" in out, out)
            rc, out = run([sys.executable, "-B", os.path.join(rp, *T.split("/"), "notes-lint.py")], rp)
            check("lint: a review file without proposals raises no review warning", "review-2026-01-02.md" not in "\n".join(l for l in out.splitlines() if l.startswith("WARN")), out)
            write(os.path.join(rp, MY, "alpha.md"), "\nNow also see `beta.md`.\n", "a")
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: a changed note, the note its new line names and a note pointing to it; not the others",
                  "# Review scope: changed" in out and f"`{MY}/alpha.md`" in out and f"`{MY}/beta.md`" in out and f"`{MY}/delta.md`" in out and "gamma.md" not in out and "scope: changed since" in out, out)
            rc, out = run(L(rp, "index", T) + ["--review-scope", "--full"], rp)
            check("review scope: --full asks for every note", "# Review scope: full (asked for a full review)" in out, out)
            check("review scope: a full review also checks AGENTS.md against the template", "## Also check" in out and "template/AGENTS.md" in out, out)
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: no entry-point item while the kit and AGENTS.md are unchanged", "Also check" not in out, out)
            cp0 = os.path.join(rp, ".myco-notes.conf")
            write(cp0, re.sub(r"(?m)^KIT_VERSION=.*$", "KIT_VERSION=9.9.9", read(cp0)))
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: a kit update since the last review adds the AGENTS.md comparison", "## Also check" in out and "the kit was updated since the last review" in out and "to 9.9.9" in out, out)
            cp = os.path.join(rp, ".myco-notes.conf")
            write(cp, "\nREVIEW_FULL_DAYS=-1\n", "a")
            rc, out = run(L(rp, "index", T) + ["--review-scope"], rp)
            check("review scope: full when the last full review is older than REVIEW_FULL_DAYS", "# Review scope: full (the last full review" in out and "REVIEW_FULL_DAYS=-1" in out, out)
            write(os.path.join(sp, MY, "lonely.md"), "---\nsummary: A note only a log still names\n---\n# Lonely\n")
            write(os.path.join(sp, MY, "logs", "moved-changelog.md"), "---\nsummary: Old changelog\n---\n# Moved\n- 2026-11-09: wrote `lonely.md`\n")
            rc, out = run(slint, sp)
            check("lint: an orphan that only a record mentions names that record", f"lonely.md:1 no other note mentions this file by name (only records do: {MY}/logs/moved-changelog.md" in out, out)

            print("secret rules (formats an agent's notes are likely to meet; values built at run time, so this file holds none)")
            sys.path.insert(0, os.path.join(kit, "tools"))
            import secret_scan as ss
            sys.path.pop(0)
            a, d, n = "AbCdEfGhIjKlMnOpQrStUvWx", "0123456789", "Zz9Yy8Xx7"
            found = {
                "Anthropic API key": "ANTHROPIC_API_KEY " + "sk-" + "ant-api03-" + a + d,
                "OpenAI API key": "key: " + "sk-" + "proj-" + a + d,
                "API key (sk-)": "sk-" + a + d,
                "Google API key": "maps " + "AI" + "za" + "Sy" + a + d + "a",
                "GitLab token": "gl" + "pat-" + a,
                "GitHub token": "gh" + "s_" + a + d,
                "Stripe key": "sk" + "_live_" + a,
                "Hugging Face token": "hf" + "_" + a + d,
                "npm token": "np" + "m_" + a + d + "ab",
                "AWS access key": "AS" + "IA" + "ABCDEFGHIJKLMNOP",
                "Slack token": "https://hooks.slack.com/services/" + "T0123/B0123/" + a,
                "JSON web token": "ey" + "JhbGciOiJIUzI1NiJ9." + "ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0." + a,
                "bearer token": "Authorization: " + "Bearer " + a + d,
                "password in a URL": "postgres://admin:" + n + "q@db.internal/app",
                "password": "pwd" + "=" + n + n,
                "password (said in words)": "the router admin password is " + n + "Ww6",
                "secret or token": "aws_secret_" + "access_key = " + a,
            }
            for rule, line in found.items():
                hit = ss.find(line)
                check(f"secret rules: {rule} is caught", hit is not None and hit[0] == rule.replace(" (said in words)", ""), f"{rule}: {hit}")
            clean = ["Authorization: Bearer <token>", "Authorization: Bearer ${API_TOKEN}", "https://user:password@example.com/",
                     "git clone https://github.com/example/notes.git", "ssh://git@host:22/repo", "cd $(pwd) && ls",
                     "risk-assessment-for-the-new-cluster-rollout-plan-2026", "postgres://admin:changeme123@db/app",
                     "the API key lives in the password manager, entry 'billing'", "bearer tokens expire after an hour", "the password is in the vault entry router-admin-2026",
                     "the admin password is stored in the password manager"]
            for line in clean:
                hit = ss.find(line)
                check(f"secret rules: no false alarm on {line[:40]!r}", hit is None, str(hit))

            inbox = os.path.join(proj, MY, "inbox")
            before = sorted(os.listdir(inbox)) if os.path.isdir(inbox) else []
            sizes = {f: os.path.getsize(os.path.join(inbox, f)) for f in before}
            rc, out = run(L(proj, "capture", T) + ["--commit", "router admin password: " + n + n], proj)
            check("capture refuses a secret before writing anything (exit 4, value not shown)",
                  rc == 4 and n not in out and sorted(os.listdir(inbox) if os.path.isdir(inbox) else []) == before
                  and all(os.path.getsize(os.path.join(inbox, f)) == s for f, s in sizes.items()), out)

            print("search: ranked results across the notes")
            sdir = os.path.join(proj, MY, "search-test")
            write(os.path.join(sdir, "nas.md"), "---\nsummary: The NAS: disks, shares and the nightly backups\n---\n# NAS\n\n## Backups\nNightly backups go to the offsite bucket.\n")
            write(os.path.join(sdir, "router.md"), "---\nsummary: The router and its firewall rules\n---\n# Router\n\nIt keeps a backup of its config on the NAS, see `nas.md`.\n")
            write(os.path.join(sdir, "fans.md"), "---\nsummary: Cooling\n---\n# Fans\n\nThe fan noise started in May.\npassword = " + n + n + "\nfan noise again\n")
            write(os.path.join(proj, MY, "logs", "old-backup-log.md"), "---\nsummary: Backup log of 2025\n---\n# Old backup log\n\nbackup backup backup nas\n")
            S = L(proj, "search", T)
            rc, out = run(S + ["backup", "nas"], proj)
            order = [l.split("`")[1] for l in out.splitlines() if l.startswith("- `")]
            check("search: the note whose summary and title hold the words ranks first", rc == 0 and order[:1] == [MY + "/search-test/nas.md"], out)
            check("search: a word matches longer words (backup finds backups) and records are marked", MY + "/logs/old-backup-log.md` (record)" in out, out)
            check("search: matching lines are shown with their line numbers", "    7: Nightly backups go to the offsite bucket." in out, out)
            rc, out = run(S + ["backup", "nas", "--notes-only"], proj)
            check("search: --notes-only leaves records out", rc == 0 and "old-backup-log" not in out, out)
            rc, out = run(S + ['"fan noise"'], proj)
            check("search: a quoted phrase matches as written; a secret-looking line is never shown",
                  rc == 0 and "fans.md" in out and n not in out, out)
            rc, out = run(S + ["--lines", "5", "password"], proj)
            check("search: a matching line that looks like a secret is hidden", "line hidden" in out and n not in out, out)
            rc, out = run(S + ["router", "zzzqqq"], proj)
            check("search: no note holds every word: best partial matches", rc == 0 and "none holds every word" in out and "router.md" in out, out)
            rc, out = run(S + ["qqqzzzxx"], proj)
            check("search: nothing found exits 1", rc == 1 and "no note mentions" in out, out)
            shutil.rmtree(sdir)
            os.remove(os.path.join(proj, MY, "logs", "old-backup-log.md"))

            print("0.41: a public graph keeps only the approved labels")
            demo = os.path.join(tmp, "public-demo")
            rc, out = run([sys.executable, os.path.join(REPO, "examples", "demo", "build_demo.py"), demo], tmp)
            check("public graph: the demo notes build", rc == 0, out[-400:])
            labels = os.path.join(tmp, "labels.json")
            write(labels, '{"sensor-node": "Sensor node", "gateway.md": "LoRa gateway", "no-such-note": "Unused"}\n')
            pub = os.path.join(tmp, "public-out")
            os.makedirs(pub)
            write(os.path.join(pub, "index.html"), "the host site's own page\n")
            bm = [sys.executable, os.path.join(demo, MY, "tools", "build-notes-map.py"), "--root", demo]
            rc, out = run(bm + ["--public", "--labels", labels, "--out", pub], demo)
            check("public graph: built, with the unused label reported", rc == 0 and "2 labelled" in out and "no-such-note" in out, out)
            check("public graph: only graph.html is written; other files in the folder stay", sorted(os.listdir(pub)) == ["graph.html", "index.html"]
                  and read(os.path.join(pub, "index.html")) == "the host site's own page\n", str(os.listdir(pub)))
            page = read(os.path.join(pub, "graph.html"))
            blob = page.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
            rest = page.replace(blob, "")
            rels = git(demo, "ls-files", "*.md")[1].split()
            subjects = [s for s in git(demo, "log", "--format=%s")[1].splitlines() if s.strip()]
            titles = []
            for rel_ in rels:
                if os.path.basename(rel_) in ("sensor-node.md", "gateway.md"):
                    continue   # a listed note's own label may well be its title
                m = re.search(r"(?m)^#\s+(.+)$", read(os.path.join(demo, *rel_.split("/"))))
                if m:
                    titles.append(re.sub(r"[`*_]", "", m.group(1)).strip())
            stems = {os.path.basename(r_)[:-3] for r_ in rels} - {"sensor-node", "gateway"}
            with open(os.path.join(SKILL, "tools", "graph-template.html"), encoding="utf-8") as fh:
                code = fh.read()   # words the page's own code uses ("state" in pinchState) are not a leak; the data must still not hold them
            leaks = ([r_ for r_ in rels if r_ in page] + [os.path.basename(r_) for r_ in rels if os.path.basename(r_) in page]
                     + [s for s in subjects if s in page] + [t for t in titles if len(t) > 3 and t in page]
                     + [s for s in stems if s in blob or (s in rest and s not in code)])
            check("public graph: no unlisted note name, title, path or commit subject anywhere in the file", not leaks, str(leaks[:8]))
            check("public graph: the listed labels are there, and nothing else names a note",
                  '"name":"Sensor node"' in blob and '"name":"LoRa gateway"' in blob and blob.count('"name"') == 2, blob[:300])
            check("public graph: plain numbers for the notes, no project title, no group names, embed mode built in",
                  '"id":0,' in blob and '"title":""' in blob and '"public":true' in blob and "Greenhouse" not in page
                  and "<title>mycelium</title>" in page and 'if(true||q' in page, blob[:200])
            rc, out = run(bm + ["--public", "--title", "My homelab", "--out", pub], demo)
            check("public graph: --title is the only title; without --labels every note is a dot",
                  rc == 0 and "<title>My homelab - mycelium</title>" in read(os.path.join(pub, "graph.html")) and '"name"' not in read(os.path.join(pub, "graph.html")), out)
            write(labels, '["not", "an object"]\n')
            rc, out = run(bm + ["--public", "--labels", labels, "--out", pub], demo)
            check("public graph: a labels file that is not one JSON object is refused", rc != 0 and "JSON object" in out, out)
            rc, out = run(bm + ["--labels", labels], demo)
            check("public graph: --labels without --public is a usage error", rc == 2, out)
            rc, out = run(bm + ["--public"], demo)
            check("public graph: --public needs --out", rc == 2 and "--out" in out, out)
            full = read(os.path.join(demo, MY, "map", "graph.html"))
            check("the full view still names its notes and stays out of embed mode unless asked", "sensor-node" in full and 'if(false||q' in full, "")

        print("0.47.0: the guided first run (setup-options, join, kept hooks, time zone)")
        import setup_options
        sp = os.path.join(tmp, "setupproj")   # a fresh repository: nothing decided yet (the one above has had a mirror and a remote)
        run(L(kit, "bootstrap") + [sp, "--name", "Setup", "--tz", "UTC"], tmp)
        so = L(sp, "setup-options", T)
        rc, out = run(so, sp)
        check("setup-options lists every option, none decided on a new repository", rc == 0 and all(o["id"] in out for o in setup_options.OPTIONS) and "not asked" in out and "(experimental)" in out, out)
        rc, out = run(so + ["--ask"], sp)
        check("setup-options --ask puts numbered questions with the recommendation, and marks team use experimental",
              rc == 0 and out.count("Recommended:") == len(setup_options.OPTIONS) - (1 if setup_options.markdown_installed() else 0) and "1." in out and "experimental" in out.lower(), out)
        body = out.split("----- show the owner exactly this -----")[1].split("----- end -----")[0]
        qs = [l for l in body.splitlines() if re.match(r"^\d+\. ", l)]
        check("--ask prints a block that can be shown as it is: numbered, one question per line (short), the recommendation on its own line, a blank line between, no ids or commands, and says to wait",
              len(qs) == out.count("Recommended:") and all(len(l) <= 170 for l in body.splitlines()) and body.count("\n\n") >= len(qs)
              and "[" not in body and "--" not in body.replace("----- end -----", "") and "STOP and wait" in out and "Numbers -> ids:" in out, out)
        rc, out = run(so + ["--ask", "--details"], sp)
        check("--ask --details gives the agent how each option is done", rc == 0 and "how:" in out and "[map-wiki]" in out, out)
        rc, out = run(so + ["--apply", "map-wiki"], sp)
        check("--apply map-wiki writes the layout and records it", rc == 0 and '"layout": "wiki"' in read(os.path.join(sp, ".myco-notes-map.json"))
              and re.search(r"\| map-wiki \| on \|", read(os.path.join(sp, MY, "setup-status.md"))), out)
        rc, out = run(so + ["--apply", "trailer"], sp)
        check("--apply trailer without a value is refused", rc == 2 and "--value" in out, out)
        rc, out = run(so + ["--apply", "trailer", "--value", "Co-Authored-By: Test <t@example.com>"], sp)
        check("--apply trailer sets AGENT_TRAILER", rc == 0 and "Co-Authored-By: Test" in read(os.path.join(sp, ".myco-notes.conf")), out)
        rc, out = run(so + ["--record", "mirror", "declined", "--note", "no place yet"], sp)
        rc2, out2 = run(so, sp)
        check("--record keeps a no, and the status shows it", rc == 0 and re.search(r"declined\s+mirror", out2) and "no place yet" in read(os.path.join(sp, MY, "setup-status.md")), out + out2)
        check("an unknown option or status is a usage error", run(so + ["--record", "nope", "on"], sp)[0] == 2 and run(so + ["--record", "mirror", "maybe"], sp)[0] == 2)
        rc, out = run(L(proj, "doctor", T), sp)
        check("doctor says how many setup options are still open", "setup option(s) not decided yet" in out, out)
        _saved = sys.modules.get("markdown")
        sys.modules["markdown"] = None   # importing it now fails, as on a machine without the package
        try:
            absent = not setup_options.markdown_installed()
            os.makedirs(os.path.join(tmp, "nomd"), exist_ok=True)
            st = dict((o["id"], s) for o, s in setup_options.states(sp))
        finally:
            if _saved is None:
                sys.modules.pop("markdown", None)
            else:
                sys.modules["markdown"] = _saved
        check("a missing markdown package is detected and the option is still to be asked (the owner decides)", absent and st["markdown"] in ("not asked", "later"), str(st))
        check("the markdown option says what it gives and how to install it, and never suggests --break-system-packages as the way",
              "plain text" in setup_options.by_id("markdown")["ask"] and "pip install --user markdown" in setup_options.by_id("markdown")["ask"]
              and "never --break-system-packages" in setup_options.by_id("markdown")["enable"])
        elsewhere = os.path.join(tmp, "elsewhere")   # a folder that is no notes repository: the tools are called by their full path (0.47.2)
        os.makedirs(elsewhere, exist_ok=True)
        bad = []
        for name, args in (("setup-options", []), ("doctor", []), ("resume", []), ("index", []), ("search", ["greenhouse"]), ("asof", ["2020-01-01"]),
                           ("notes-lint.py", []), ("build-notes-map.py", ["--out", os.path.join(tmp, "elsewhere-map")])):
            cmd = [sys.executable, os.path.join(sp, *T.split("/"), name)] if name.endswith(".py") else L(sp, name, T)   # the lint and the map builder have no launcher
            rc, out = run(cmd + args, elsewhere)
            if "not a Myco Notes repository" in out or "not inside a git" in out or rc not in (0, 1):
                bad.append((name, rc, out[:120]))
        check("tools called by their full path from a folder outside the notes repository find their own repository", not bad, str(bad))
        rc, out = run(L(sp, "setup-options", T) + ["--root", elsewhere], elsewhere)
        check("an explicit --root that is no notes repository is still refused, with a hint", rc == 2 and "pass --root" in out, out)
        tpl_conf = read(os.path.join(SKILL, "template", ".myco-notes.conf"))
        missing_keys = sorted(setup_options.conf_template_keys(tpl_conf) - setup_options.covered_keys() - {"MYCO_DIR", "NOTES_DIR"})
        check("every setting of the conf template is on the option list or in a group named there (a new setting cannot be forgotten)", not missing_keys, str(missing_keys))
        fresh = setup_options.HEAD.format(tools="{{TOOLS_DIR}}") + "\n".join(f"| {o['id']} |  |  |  |" for o in setup_options.OPTIONS) + "\n"
        check("the starter setup-status.md equals what the tool writes for an empty status", read(os.path.join(SKILL, "template", "notes", "setup-status.md")) == fresh)
        check("the starter setup-status.md is a starter note an update offers", any(r == "setup-status.md" for r, _v, _w in _myco.TEMPLATE_NOTES_ADDED))
        skill_md = read(os.path.join(SKILL, "SKILL.md"))
        check("SKILL.md routes 'start the myco notes here' to setup.md and a clone to join.md, and both mode files exist",
              "start the myco notes here" in skill_md.lower() and "modes/join.md" in skill_md and os.path.isfile(os.path.join(SKILL, "modes", "join.md"))
              and "setup-options --ask" in read(os.path.join(SKILL, "modes", "setup.md")) and "setup-options --ask" in read(os.path.join(SKILL, "modes", "join.md")))
        check("the entry-point template and the owner's page name the options and the experimental team use",
              "setup-options" in read(os.path.join(SKILL, "template", "AGENTS.md")) and "experimental" in read(os.path.join(SKILL, "template", "notes", "getting-started.md")).lower()
              and "experimental" in read(os.path.join(SKILL, "docs", "TEAM.md")).lower())
        tz = os.path.join(tmp, "tzcheck")
        rc, out = run(L(kit, "bootstrap") + [tz, "--name", "Tz", "--tz", "MST (UTC-7)"], tmp)
        check("a time zone that is not an IANA name is said so, kept as text in AGENTS.md and left out of the conf",
              rc == 0 and "not an IANA time zone" in out and 'TIMEZONE=""' in read(os.path.join(tz, ".myco-notes.conf")) and "MST (UTC-7)" in read(os.path.join(tz, "AGENTS.md")), out)
        tz2 = os.path.join(tmp, "tzcheck2")
        rc, out = run(L(kit, "bootstrap") + [tz2, "--name", "Tz", "--tz", "America/Phoenix"], tmp)
        check("an IANA name is written into the conf", rc == 0 and 'TIMEZONE="America/Phoenix"' in read(os.path.join(tz2, ".myco-notes.conf")) and "not an IANA" not in out, out)
        if not WIN:   # a hook file of the folder's own is kept: nothing replaces core.hooksPath, and notes-commit scans for secrets itself
            code = os.path.join(tmp, "codeproj")
            git(tmp, "init", "-q", code)
            git(code, "config", "user.email", "t@example.com")
            git(code, "config", "user.name", "T")
            write(os.path.join(code, ".husky", "pre-commit"), "#!/bin/sh\nexit 0\n")
            git(code, "config", "core.hooksPath", ".husky")
            write(os.path.join(code, "README.md"), "# app\n")
            git(code, "add", "-A")
            git(code, "commit", "-qm", "init")
            rc, out = run(L(kit, "bootstrap") + [code, "--name", "App", "--adopt", "--no-backup"], tmp)
            check("adopting a code project keeps its own core.hooksPath and says so", rc == 0 and git(code, "config", "core.hooksPath")[1].strip() == ".husky" and "left alone" in out, out)
            write(os.path.join(code, MY, "plans", "leak.md"), "token ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789AB\n")
            rc, out = run(L(code, "notes-commit", T) + ["add a secret"], code)
            check("notes-commit scans for secrets itself when the project's own hooks stay", rc != 0 and "possible secret" in out, out)
    finally:
        def _force(func, path, _exc):
            os.chmod(path, 0o700)
            func(path)
        shutil.rmtree(tmp, onerror=_force)
    print(f"\npassed {passed}, failed {failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
