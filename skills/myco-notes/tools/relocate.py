#!/usr/bin/env python3
"""relocate: move an existing notes repository into the single-folder layout (or rename that folder) and fix the paths that name it.

  python3 <kit>/tools/relocate.py --root PROJECT [--myco-dir myco-notes] [--apply] [--no-refresh]
  tools/relocate [--myco-dir myco-notes] [--apply]            (from the project's own tools folder, on Linux and macOS)

Updating a notes repository that already uses the single folder: run the same command from a newer kit. There is nothing to move, so it only refreshes the
project's tools and docs from that kit (dry run lists the new and changed files; --apply copies them; never bootstrap, never your notes, conf or
AGENTS.md) and tells you what else is worth checking (NEW_FOLDERS in the conf, the AGENTS.md rule about exit code 3).

Before 0.6.0 a notes repository had notes/, tools/, docs/ and notes-map/ at the repository root. The single-folder layout puts the notes
themselves, tools/, docs/ and map/ inside one folder (default myco-notes/), so the root stays free for the project's own folders.
The same command renames the folder when the repository already uses it (--myco-dir new-name).

Review files (format 1.2): `relocate.py --root PROJECT --move-reviews [--apply]` moves the review files that older repositories kept in
<notes>/plans/ into <notes>/reviews/ (git mv) and rewrites the paths that name them in the notes (never in the history folders); the dry run lists
both. It also sets FORMAT_VERSION=1.2. It does not commit, and it does not touch AGENTS.md or the map's own configuration: it tells you what to propose.

Dry run by default: it prints the moves and the text changes and touches nothing. With --apply it
  1. moves the folders (git mv for tracked files), keeping the folder names you use (a docs folder called myco-docs stays myco-docs)
  2. rewrites path references in .md, .yml, .yaml and .json files, the conf, .gitignore and CODEOWNERS, but only where the text names a
     path that really existed (so prose such as "release notes/changes" is left alone)
  3. updates .myco-notes.conf (MYCO_DIR, NOTES_DIR, TOOLS_DIR, DOCS_DIR, MAP_DIR), .gitignore and core.hooksPath
  4. when run from a kit folder (not from the project's own tools), refreshes the project's tools and docs from that kit, and a copy of
     the skill kept for agents under .claude/skills/myco-notes or .agents/skills/myco-notes, if the repository has one
     (--no-refresh to skip), because older tools do not understand the new layout
It does not commit: review `git status` and `git diff`, run the lint, then commit with the notes-commit tool. The old generated map
folder is left in place; delete it yourself when you are happy. Undo: git restore --staged --worktree . (before committing), or revert.
On Windows run it from the kit folder, not from the project's own tools folder (Windows cannot move a folder it is running from).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import _myco  # noqa: E402

TEXT_EXT = (".md", ".yml", ".yaml", ".json")
TEXT_NAMES = {".gitignore", "CODEOWNERS", ".myco-notes.conf", ".myco-notes-lint-ignore"}
SKIP_NAMES = {".git", "__pycache__", "node_modules", "site"}
NOT_COPIED = {"bootstrap", "bootstrap.cmd", "bootstrap.py", "__pycache__"}
MAX_TEXT = 5_000_000


def fail(msg, code=1):
    print(f"relocate: {msg}", file=sys.stderr)
    sys.exit(code)


def under(rel, d):
    return rel == d or rel.startswith(d + "/")


def absp(root, rel):
    return os.path.join(root, *rel.split("/"))


def list_tree(root, rel_dirs):
    """Every file and folder (relative, forward slashes) in and below the given folders."""
    out = set()
    for d in rel_dirs:
        base = absp(root, d)
        if not os.path.isdir(base):
            continue
        out.add(d)
        for dp, dn, fn in os.walk(base):
            dn[:] = [x for x in dn if x not in {"__pycache__", ".git"}]
            for n in dn + fn:
                out.add(os.path.relpath(os.path.join(dp, n), root).replace(os.sep, "/"))
    return out


def lint_summary(root, tools_rel):
    lint = os.path.join(absp(root, tools_rel), "notes-lint.py")
    if not os.path.isfile(lint):
        return "lint not available"
    r = subprocess.run([sys.executable, "-B", lint, "--root", root, "--quiet"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in (r.stdout or "").splitlines() if l.startswith("notes-lint:")]
    return lines[-1] if lines else "lint printed no summary"


def main():
    _myco.utf8_console()
    ap = argparse.ArgumentParser(prog="relocate", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=None, help="the notes project (default: the repository this tools folder belongs to)")
    ap.add_argument("--myco-dir", default="myco-notes")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--no-refresh", action="store_true")
    ap.add_argument("--move-reviews", action="store_true", help="move the review files from <notes>/plans/ to <notes>/reviews/ (format 1.2) and rewrite the paths that name them")
    a = ap.parse_args()

    root = _myco.toplevel(os.path.abspath(a.root) if a.root else HERE)
    if not root or not os.path.isfile(os.path.join(root, ".myco-notes.conf")):
        fail("no .myco-notes.conf at the repository root; run this on a Myco Notes project (pass --root PROJECT)")
    my = _myco._rel(a.myco_dir)
    if not my or "/" in my or my.startswith("."):
        fail("--myco-dir must be one plain folder name, for example myco-notes", 2)

    conf = _myco.load_conf(root)
    old = _myco.layout(root, conf)
    self_run = under(os.path.realpath(HERE).replace(os.sep, "/"), os.path.realpath(absp(root, old["tools"])).replace(os.sep, "/"))
    if self_run and _myco.IS_WINDOWS and a.apply:
        fail("Windows cannot move the folder this command runs from. Run it from the kit folder instead:\n"
             f"  python <kit>\\tools\\relocate.py --root \"{root}\" --apply")
    if a.apply and _myco.git("-C", root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        fail("the working tree has uncommitted changes; commit or stash them first so the move is one reviewable change")

    if a.move_reviews:
        return move_reviews(root, old, conf, a)

    umbrella = bool(old["myco"]) and all(under(old[k], old["myco"]) for k in ("notes", "tools", "docs", "map"))
    if umbrella:
        if old["myco"] == my:
            return refresh_only(root, old, conf, a, self_run)
        new = {k: my + old[k][len(old["myco"]):] for k in ("notes", "tools", "docs", "map")}
        moves = [(old["myco"], my)]
        pairs = [(old["myco"] + "/", my + "/")]
        oldset = list_tree(root, [old["myco"]])
    else:
        new = {"notes": my, "tools": my + "/" + old["tools"].rsplit("/", 1)[-1], "docs": my + "/" + old["docs"].rsplit("/", 1)[-1], "map": my + "/map"}
        moves = []
        if old["notes"] != my:
            if os.path.isdir(absp(root, my)) and os.listdir(absp(root, my)):
                fail(f"{my}/ already exists and is not empty; choose another --myco-dir or empty it first")
            for child in sorted(os.listdir(absp(root, old["notes"]))) if os.path.isdir(absp(root, old["notes"])) else []:
                moves.append((old["notes"] + "/" + child, my + "/" + child))
        for k in ("tools", "docs"):
            if os.path.isdir(absp(root, old[k])) and old[k] != new[k] and not under(old[k], old["notes"]):
                moves.append((old[k], new[k]))
        pairs = [(old[k] + "/", new[k] + "/") for k in ("notes", "tools", "docs", "map") if old[k] != new[k]]
        oldset = list_tree(root, [old["notes"], old["tools"], old["docs"]])
        dsts = [d for _s, d in moves]
        srcs = {s for s, _d in moves}
        if len(set(dsts)) != len(dsts):
            fail("two folders would land on the same name inside " + my + "/ (for example a notes subfolder called tools or docs); rename one first")
        for _s, d in moves:
            if os.path.exists(absp(root, d)) and d not in srcs:
                fail(f"{d} already exists; move it away first")

    old_map_prefix = old["map"] + "/"
    newp = dict(pairs)
    alts = "|".join(re.escape(p) for p, _ in sorted(pairs, key=lambda x: -len(x[0])))
    pat = re.compile(r"(?<![\w./~-])(" + alts + r")([^\s`'\")\]|,;<>]*)") if alts else None
    counter = {"n": 0}

    def repl(m):
        pfx, rest = m.group(1), m.group(2)
        core = rest.rstrip(".:!?")
        s = m.string
        prev = s[m.start() - 1] if m.start() else "\n"
        nxt = s[m.end()] if m.end() < len(s) else "\n"
        if core == "":
            ok = prev in "`(\"'=\n" and nxt in "`)\"'\n ,.;:"
        elif core.startswith("*"):
            ok = True
        elif pfx == old_map_prefix and not umbrella:
            ok = core.split("/")[0] in ("index.html", "p", "raw")
        else:
            ok = (pfx + core).rstrip("/") in oldset
        if not ok:
            return m.group(0)
        counter["n"] += 1
        return newp[pfx] + rest

    skip_dirs = [old["tools"], old["map"], *lay_data(conf)]
    rewritten, per_file = {}, {}
    for dp, dn, fn in os.walk(root):
        reldir = os.path.relpath(dp, root).replace(os.sep, "/")
        dn[:] = sorted(d for d in dn if d not in SKIP_NAMES and not any(under(d if reldir == "." else reldir + "/" + d, s) for s in skip_dirs))
        for f in sorted(fn):
            if not (f.endswith(TEXT_EXT) or f in TEXT_NAMES):
                continue
            p = os.path.join(dp, f)
            rel = f if reldir == "." else reldir + "/" + f
            try:
                if os.path.getsize(p) > MAX_TEXT:
                    continue
                with open(p, encoding="utf-8", newline="") as fh:
                    text = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
            counter["n"] = 0
            out = pat.sub(repl, text) if pat else text
            if out != text:
                rewritten[rel] = out
                per_file[rel] = counter["n"]

    print(f"relocate: {'APPLYING' if a.apply else 'dry run (nothing is changed; add --apply to do it)'}")
    print(f"  project: {root}")
    print("  layout now : " + ", ".join(f"{k}={old[k]}" for k in ("notes", "tools", "docs", "map")))
    print("  layout new : " + ", ".join(f"{k}={new[k]}" for k in ("notes", "tools", "docs", "map")))
    print(f"  moves ({len(moves)}):")
    for s, d in moves[:40]:
        print(f"    {s} -> {d}")
    if len(moves) > 40:
        print(f"    ... and {len(moves) - 40} more")
    print(f"  path references to rewrite: {sum(per_file.values())} in {len(per_file)} files" + ("" if not per_file else " (most: " + ", ".join(f"{k} {v}" for k, v in sorted(per_file.items(), key=lambda kv: -kv[1])[:4]) + ")"))
    refresh = not a.no_refresh and not self_run
    print("  tools and docs refreshed from this kit: " + ("yes" if refresh else "no (" + ("run from the project's own tools folder" if self_run else "--no-refresh") + ")"))
    print(f"  lint before: {lint_summary(root, old['tools'])}")
    if not a.apply:
        return 0

    def newpath(rel):
        for s, d in moves:
            if under(rel, s):
                return d + rel[len(s):]
        return rel

    if not umbrella:
        os.makedirs(absp(root, my), exist_ok=True)       # (a renamed folder must not exist yet, or git mv would move into it)
    for s, d in moves:
        src, dst = absp(root, s), absp(root, d)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if _myco.git("-C", root, "mv", s, d).returncode != 0:        # untracked or ignored files: plain move
            shutil.move(src, dst)
    if not umbrella and old["notes"] != my and os.path.isdir(absp(root, old["notes"])) and not os.listdir(absp(root, old["notes"])):
        os.rmdir(absp(root, old["notes"]))
    for rel, text in rewritten.items():
        with open(absp(root, newpath(rel)), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    cp = os.path.join(root, ".myco-notes.conf")
    with open(cp, encoding="utf-8", newline="") as fh:
        ctext = fh.read()
    for key, val in (("MYCO_DIR", my), ("NOTES_DIR", new["notes"]), ("TOOLS_DIR", new["tools"]), ("DOCS_DIR", new["docs"]), ("MAP_DIR", new["map"])):
        ctext = _myco.set_conf_key(ctext, key, val)
    with open(cp, "w", encoding="utf-8", newline="") as fh:
        fh.write(ctext)
    _myco.record_kit_version(root)
    gi = os.path.join(root, ".gitignore")
    gtext = open(gi, encoding="utf-8", newline="").read() if os.path.isfile(gi) else ""
    if new["map"] + "/" not in [l.strip() for l in gtext.splitlines()]:
        with open(gi, "w", encoding="utf-8", newline="") as fh:
            fh.write(gtext + ("" if gtext.endswith("\n") or not gtext else "\n") + new["map"] + "/\n")

    if refresh:
        shutil.copytree(HERE, absp(root, new["tools"]), dirs_exist_ok=True, ignore=lambda d, names: [n for n in names if n in NOT_COPIED])
        for dst_rel in skill_copies(root):
            shutil.copytree(KIT, absp(root, dst_rel), dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        kit_docs = os.path.join(KIT, "docs")
        if os.path.isdir(kit_docs):
            os.makedirs(absp(root, new["docs"]), exist_ok=True)
            for f in os.listdir(kit_docs):
                if f.endswith(".md"):
                    shutil.copy2(os.path.join(kit_docs, f), os.path.join(absp(root, new["docs"]), f))
    _myco.git("-C", root, "config", "core.hooksPath", new["tools"] + "/hooks")
    if not _myco.IS_WINDOWS:
        for d in (new["tools"], new["tools"] + "/hooks"):
            full = absp(root, d)
            if os.path.isdir(full):
                for f in os.listdir(full):
                    p = os.path.join(full, f)
                    if os.path.isfile(p):
                        os.chmod(p, os.stat(p).st_mode | 0o111)

    print(f"  lint after : {lint_summary(root, new['tools'])}")
    print(f"""
relocate: done, nothing committed. Next:
  1. git status and git diff --stat: review the moves and the {sum(per_file.values())} rewritten references.
  2. {new['tools']}/notes-lint.py : the warning count should not be higher than "lint before" above.
  3. python3 {new['tools']}/build-notes-map.py, then commit: {new['tools']}/notes-commit "Move the notes into {my}/ (Myco Notes 0.6 layout)"
  4. Delete the old generated map folder ({old['map']}/) if it is still there, and update anything outside this repository that names the old
     paths (mirror or sync commands, scheduled jobs, CI settings, other tools).
  Undo before committing: git restore --staged --worktree . and remove {my}/ if it is left over.""")
    return 0


def move_reviews(root, lay, conf, a):
    """Review files from <notes>/plans/ to <notes>/reviews/ (FORMAT.md 7.1), with the paths that name them. Dry run unless --apply."""
    old_dir = lay["notes"] + "/plans"
    moves = [(r, lay["reviews"] + "/" + r.rsplit("/", 1)[1]) for r in _myco.review_paths(root, lay) if r.startswith(old_dir + "/")]
    print(f"relocate: move reviews, {'APPLYING' if a.apply else 'dry run (nothing is changed; add --apply to do it)'}")
    print(f"  project: {root}")
    if not moves:
        print(f"  no review files in {old_dir}/ ; nothing to move.")
        return 0
    taken = [d for _s, d in moves if os.path.exists(absp(root, d))]
    if taken:
        fail("these already exist in " + lay["reviews"] + "/ : " + ", ".join(taken) + "; look at them first (same name in both places)")
    skip = {lay["map"], lay["tools"], lay["docs"], *lay["data"], *_myco.AGENT_SKILL_DIRS,
            *(lay["notes"] + "/" + h for h in lay["history"])}
    names = sorted({s.rsplit("/", 1)[1] for s, _d in moves}, key=lambda n: -len(n))
    pat = re.compile(r"(?<![\w~-])((?:\.\./)*)(?:" + re.escape(lay["notes"]) + r"/)?plans/(" + "|".join(re.escape(n) for n in names) + r")(?![\w-])")
    edits = {}
    for dp, dn, fn in os.walk(root):
        reldir = os.path.relpath(dp, root).replace(os.sep, "/")
        dn[:] = sorted(d for d in dn if d not in SKIP_NAMES and (d if reldir == "." else reldir + "/" + d) not in skip)
        for f in sorted(fn):
            if not f.endswith(".md"):
                continue
            rel = f if reldir == "." else reldir + "/" + f
            full = os.path.join(dp, f)
            if os.path.getsize(full) > MAX_TEXT:
                continue
            with open(full, encoding="utf-8", errors="surrogateescape", newline="") as fh:
                text = fh.read()
            new, n = pat.subn(lambda m: m.group(0)[:m.start(2) - m.start(0) - len("plans/")] + "reviews/" + m.group(2), text)
            if n:
                edits[rel] = (n, new)
    print(f"  review files to move ({len(moves)}), plans/ to reviews/:" + "".join(f"\n    {s} -> {d}" for s, d in moves[:60]) + ("\n    ..." if len(moves) > 60 else ""))
    print(f"  path references to rewrite: {sum(n for n, _ in edits.values())} in {len(edits)} files" + "".join(f"\n    ~ {k} ({v[0]})" for k, v in sorted(edits.items())[:40]))
    print("  Not rewritten: the history folders (logs, archive, inbox, sources, imported), the tools, docs and map folders.")
    fv = conf.get("FORMAT_VERSION", "1.0").strip().strip("\"'") or "1.0"
    if _myco.vkey(fv) < _myco.vkey(_myco.FORMAT_VERSION):
        print(f"  .myco-notes.conf: FORMAT_VERSION {fv} -> {_myco.FORMAT_VERSION}")
    print(f"  lint before: {lint_summary(root, lay['tools'])}")
    if a.apply:
        os.makedirs(absp(root, lay["reviews"]), exist_ok=True)
        for s, d in moves:
            if _myco.git("-C", root, "mv", s, d).returncode != 0:         # not tracked yet: a plain rename
                os.rename(absp(root, s), absp(root, d))
        for rel, (_n, new) in edits.items():
            rel = next((d for s, d in moves if s == rel), rel)             # a moved review file is edited at its new place
            with open(absp(root, rel), "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
                fh.write(new)
        cp = os.path.join(root, ".myco-notes.conf")
        with open(cp, encoding="utf-8", newline="") as fh:
            ctext = fh.read()
        if _myco.vkey(fv) < _myco.vkey(_myco.FORMAT_VERSION):
            with open(cp, "w", encoding="utf-8", newline="") as fh:
                fh.write(_myco.set_conf_key(ctext, "FORMAT_VERSION", _myco.FORMAT_VERSION))
        print(f"  lint after : {lint_summary(root, lay['tools'])}")
    print("\nrelocate: " + ("done, nothing committed. Next:" if a.apply else "this was a dry run. With --apply it does the above, then:"))
    print(f"  1. git status; run {lay['tools']}/notes-lint.py (a relative link between a moved review and a plan may need a fix) and rebuild the map.")
    print(f"  2. Commit: {lay['tools']}/notes-commit \"Move the review files to {lay['reviews']}/\"; add a sync-log line (kind upgrade).")
    tips = ["AGENTS.md: the review line should say " + lay["reviews"] + "/review-<date>.md (the kit's template/AGENTS.md has it); propose the change to the owner, do not edit the entry point unasked."]
    try:
        with open(os.path.join(root, ".myco-notes-map.json"), encoding="utf-8") as fh:
            mc = json.load(fh)
    except (OSError, ValueError):
        mc = {}
    if isinstance(mc, dict) and any(isinstance(g, dict) and any(str(p).rstrip("/") == old_dir for p in g.get("prefixes", [])) for g in mc.get("groups", [])):
        tips.append(f".myco-notes-map.json has a group with the prefix {old_dir}/ : the moved reviews fall out of it. Ask the owner whether to add a group "
                    f"(for example id reviews, name Reviews, prefix {lay['reviews']}/) or add the prefix to that group.")
    for i, tip in enumerate(tips, 3):
        print(f"  {i}. {tip}")
    if a.apply:
        print("  Undo before committing: git restore --staged --worktree . ; the moved files return to plans/.")
    return 0


def same_text(a, b):
    """Files are the same when their bytes match, ignoring a Windows checkout's CRLF line endings."""
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read().replace(b"\r\n", b"\n") == fb.read().replace(b"\r\n", b"\n")
    except OSError:
        return False


def kit_version():
    return _myco.VERSION


def skill_copies(root):
    """Copies of the skill kept in the notes repository for agents (.claude/skills/myco-notes and the like): refreshed with the tools."""
    return [d + "/myco-notes" for d in _myco.AGENT_SKILL_DIRS if os.path.isfile(absp(root, d + "/myco-notes/SKILL.md"))
            and os.path.realpath(absp(root, d + "/myco-notes")) != os.path.realpath(KIT)]


def refresh_only(root, old, conf, a, self_run):
    """The repository already has the layout: refresh its tools and docs from this kit (dry run unless --apply)."""
    my = old["myco"]
    if a.no_refresh or self_run:
        why = "--no-refresh" if a.no_refresh else "this is the project's own tools folder, so there is no newer kit to copy from; run relocate.py from a newer kit folder"
        print(f"relocate: the repository already uses {my}/ ; nothing to do ({why})")
        return 0
    plan = []                      # (kit file, project file, label)
    for src_dir, dst_rel, only_md in ((HERE, old["tools"], False), (os.path.join(KIT, "docs"), old["docs"], True)):
        if not os.path.isdir(src_dir):
            continue
        for dp, dn, fn in os.walk(src_dir):
            dn[:] = [d for d in dn if d not in NOT_COPIED]
            for f in sorted(fn):
                if f in NOT_COPIED or (only_md and not f.endswith(".md")) or (only_md and dp != src_dir):
                    continue
                rel = os.path.relpath(os.path.join(dp, f), src_dir).replace(os.sep, "/")
                plan.append((os.path.join(dp, f), absp(root, dst_rel + "/" + rel), dst_rel + "/" + rel))
    for dst_rel in skill_copies(root):   # the whole skill folder, as the kit ships it
        for dp, dn, fn in os.walk(KIT):
            dn[:] = [d for d in dn if d != "__pycache__"]
            for f in sorted(fn):
                if f.endswith(".pyc"):
                    continue
                rel = os.path.relpath(os.path.join(dp, f), KIT).replace(os.sep, "/")
                plan.append((os.path.join(dp, f), absp(root, dst_rel + "/" + rel), dst_rel + "/" + rel))
    new_f = [p for p in plan if not os.path.exists(p[1])]
    changed = [p for p in plan if os.path.exists(p[1]) and not same_text(p[0], p[1])]
    same = len(plan) - len(new_f) - len(changed)
    print(f"relocate: {'APPLYING' if a.apply else 'dry run (nothing is changed; add --apply to do it)'}")
    print(f"  project: {root}")
    print(f"  the repository already uses {my}/ ; nothing to move. Refreshing tools and docs from this kit (version {kit_version()}).")
    print(f"  new files ({len(new_f)}):" + "".join(f"\n    + {p[2]}" for p in new_f[:40]))
    print(f"  changed files ({len(changed)}):" + "".join(f"\n    ~ {p[2]}" for p in changed[:60]))
    print(f"  unchanged: {same}. Not touched: bootstrap, your notes, AGENTS.md, .gitignore; .myco-notes.conf only gets KIT_VERSION (and FORMAT_VERSION when missing).")
    print(f"  lint before: {lint_summary(root, old['tools'])}")
    if a.apply:
        for src, dst, _label in new_f + changed:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
        _myco.git("-C", root, "config", "core.hooksPath", old["tools"] + "/hooks")
        _myco.record_kit_version(root)
        if not _myco.IS_WINDOWS:
            for d in (old["tools"], old["tools"] + "/hooks"):
                full = absp(root, d)
                if os.path.isdir(full):
                    for f in os.listdir(full):
                        p = os.path.join(full, f)
                        if os.path.isfile(p):
                            os.chmod(p, os.stat(p).st_mode | 0o111)
        print(f"  lint after : {lint_summary(root, old['tools'])}")
    if not new_f and not changed:
        print("\nrelocate: tools and docs are already the same as this kit; nothing to refresh.")
    tips = []
    if "NEW_FOLDERS" not in conf:
        tips.append("NEW_FOLDERS is not set in .myco-notes.conf, so notes-commit stops and asks about every new root folder or file (the default, ask). Ask the owner whether they want ask, add, ignorelint or ignoreall and add the line.")
    try:
        agents = open(os.path.join(root, "AGENTS.md"), encoding="utf-8").read()
    except OSError:
        agents = ""
    if agents and "exit code 3" not in agents:
        tips.append("AGENTS.md does not tell agents what to do when notes-commit exits with code 3 (new root folders). Add the bullet from the kit's template/AGENTS.md (the one starting 'If notes-commit stops with exit code 3').")
    if agents and "summary:" not in agents:
        tips.append("AGENTS.md has no 'Questions and reviews' section (note index, keeping answers, reviews with proposed fixes, summaries, the sync-log form). Propose it from the kit's template/AGENTS.md to the owner.")
    if agents and "review-scope" not in agents:
        tips.append("AGENTS.md does not tell agents to start a review with `index --review-scope` (method 21.5). Propose the review line from the kit's template/AGENTS.md to the owner.")
    new_notes = _myco.missing_template_notes(root, _myco.layout(root), conf.get("KIT_VERSION", "").strip().strip("\"'"))
    if new_notes:
        tips.append("The kit's starter notes gained notes this repository does not have: " + "; ".join(f"{r} ({w}, since {v})" for r, v, w in new_notes)
                    + ". Offer each to the owner in one line in the upgrade review; create it from the kit's template/notes/ only on a yes.")
    try:
        with open(os.path.join(root, ".myco-notes-map.json"), encoding="utf-8") as fh:
            map_cfg = json.load(fh)
    except (OSError, ValueError):
        map_cfg = {}
    if _myco.vkey(conf.get("KIT_VERSION", "").strip().strip("\"'")) < _myco.vkey("0.43.0") and not (isinstance(map_cfg, dict) and map_cfg.get("layout")):
        tips.append("New since 0.43.0: the notes map has an optional wiki layout (a tree of the groups, breadcrumbs, an outline, 'what links here' with summaries, recent changes, search across the text, and a theme of the project's own). "
                    "Tell the owner in one line and offer it; on a yes add \"layout\": \"wiki\" to .myco-notes-map.json (create the file if it is missing; keep its other keys), rebuild the map and show the owner the result. "
                    "Without a yes the classic map stays. Optional colours, fonts and radius: \"theme\" (docs/REFERENCE.md section 7).")
    tips.append(f"Run `{old['tools']}/setup-options --ask --since {conf.get('KIT_VERSION', '0').strip().strip(chr(34) + chr(39)) or '0'}` (from the new kit if the repository's own copy is still missing): it lists the options the kit has gained since this repository was made "
                "(the notes map as a wiki, a second copy, the agent's commit line, ...) as numbered questions. Show the owner the block it prints (a numbered list, one short question per line), then wait for the answer; "
                "apply only the yeses (`setup-options --apply ID`) and record every answer (`setup-options --record ID on|declined|later`).")
    waiting = [r for r in _myco.review_paths(root, _myco.layout(root)) if r.startswith(_myco.layout(root)["notes"] + "/plans/")]
    if waiting:
        lay0 = _myco.layout(root)
        tips.append(f"New since 0.44.0 (format 1.2): review files have their own folder, {lay0['reviews']}/. {len(waiting)} still sit in {lay0['notes']}/plans/ among the plans. "
                    f"Tell the owner in one line and offer to move them: `python3 <kit>/tools/relocate.py --root {root} --move-reviews` is a dry run that lists the renames and the "
                    "paths it would rewrite; add --apply only on a yes, then lint and commit. Until then everything keeps working (the tools read both places), and new reviews go to the new folder.")
    tips.append(f"Offer the owner an upgrade review (method 21.4): {old['tools']}/index --missing lists the notes without a summary; propose summaries in batches of about 20 and apply only what the owner confirms. Records (logs, archive, inbox, older sync-log lines) keep their form.")
    print("\nrelocate: " + ("done, nothing committed. Next:" if a.apply else "this was a dry run. With --apply it copies the files above, then:"))
    print(f"  1. git status and git diff --stat; run {old['tools']}/notes-lint.py and python3 {old['tools']}/build-notes-map.py (it writes the graph view too).")
    print(f"  2. Commit: {old['tools']}/notes-commit \"Update the Myco Notes tools and docs to {kit_version()}\"")
    for i, t in enumerate(tips, 3):
        print(f"  {i}. {t}")
    if a.apply:
        print("  Undo before committing: git restore --staged --worktree . and delete any new untracked tool files listed above.")
    return 0


def lay_data(conf):
    return [d for d in (_myco._rel(x) for x in conf.get("DATA_DIRS", "").split()) if d]


if __name__ == "__main__":
    sys.exit(main())
