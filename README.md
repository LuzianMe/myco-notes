# Myco Notes

*Myco Notes is a framework for project notes that your AI agent keeps true: a method, an open format, and tools that check it.*

[![test](https://github.com/LuzianMe/myco-notes/actions/workflows/test.yml/badge.svg)](https://github.com/LuzianMe/myco-notes/actions/workflows/test.yml) [![live demo](https://img.shields.io/badge/live%20demo-mycelium%20view-3fbfa8)](https://luzianme.github.io/myco-notes/graph.html) [![release](https://img.shields.io/github/v/release/LuzianMe/myco-notes)](CHANGELOG.md) [![license](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

**Your AI agent forgets everything between sessions. Your notes should not.** Myco Notes keeps a project's knowledge in plain Markdown and git, and keeps it **true**: every change is written down with its evidence, notes name the notes they relate to, nothing secret gets committed, and nothing is deleted, only superseded. Linked together, a project's notes form a **mycelium**: in plain terms a *notebase*, what a codebase is to code.

## Install, update, use

Pick your agent. All three do the same thing in the end: you open a session in your project and say **"start the myco notes here"**.

### Claude Code
1. **Install** (once, in any Claude Code session):
   ```
   /plugin marketplace add LuzianMe/myco-notes
   /plugin install myco-notes@myco-notes
   ```
   Then start a new session so the skill loads.
2. **Use:** open Claude Code in your project and say *"start the myco notes here"*. The agent guides you through the whole setup (below).
3. **Update:** `/plugin marketplace update myco-notes`, then update the plugin from the `/plugin` menu (in a terminal: `claude plugin marketplace update myco-notes`, then `claude plugin update myco-notes@myco-notes`); start a new session. Then, in each notes repository, say *"update this notes repository to the new Myco Notes version"*.

### OpenAI Codex
1. **Install** (once, in a terminal):
   ```bash
   codex plugin marketplace add LuzianMe/myco-notes
   codex plugin add myco-notes@myco-notes
   ```
   Start a new Codex session. (No plugin system? See "Other agents" below: Codex also reads skills from `~/.agents/skills`.)
2. **Use:** open Codex in your project and say *"start the myco notes here"*. Codex runs in a sandbox: it may ask for your approval to write outside the project folder, to commit (the `.git` folder is protected) or to use the network (a mirror, a push). Say yes once per kind, or run the one command it names in your own terminal.
3. **Update:** `codex plugin marketplace upgrade`, then a new session; then say *"update this notes repository to the new Myco Notes version"* in each notes repository.

### Other agents, or no agent
- **An agent that reads [Agent Skills](https://agentskills.io/specification):** clone this repository and copy or link `skills/myco-notes/` into the agent's skills folder (it is self-contained), then say *"start the myco notes here"*. Update: `git pull`, and say *"update this notes repository to the new Myco Notes version"*.
- **Codex by hand:** `git clone https://github.com/LuzianMe/myco-notes.git ~/.agents/myco-notes-kit`, then `mkdir -p ~/.agents/skills && ln -s ~/.agents/myco-notes-kit/skills/myco-notes ~/.agents/skills/myco-notes`; restart Codex.
- **Any other agent:** clone this repository and tell it to read `skills/myco-notes/SKILL.md` as a procedure; once a notes repository exists, point it at the repository's `AGENTS.md`.
- **No agent:** see [Without an agent](#without-an-agent).

### What happens when you say "start the myco notes here"
The agent does not just pick defaults; it guides you in two rounds (say **"defaults"** to accept every recommendation):
1. **The basics, in one message:** where the notes live (recommended: their own folder next to your project, so the project stays untouched), project name, owner, time zone, which folders are data and not notes, and what to do with new folders. It creates the repository and tells you in plain words what you now have.
2. **The options, in one message,** each answered yes, no or later and kept in `myco-notes/setup-status.md`:
   - the Python `markdown` package, if missing (for fully formatted map pages);
   - the notes map as a wiki, and building and opening the map and the network view;
   - solo or shared use, and a mark on commits the agent makes;
   - a second copy of the notes and a restore drill;
   - filling the first notes from your README and docs, and a pointer in your project's own `AGENTS.md`.
3. **A first try:** it fills the first notes with you, builds the map, saves one quick note and tells you what to say next. Later, *"finish setting up the notes"* or *"what else can Myco Notes do?"* asks the open options again.

If a teammate already made the notes repository and you cloned it, the same sentence *joins* it instead (hook switched on for your clone, a short tour, no new repository). Sharing with a team is **experimental**: the kit's tests cover the mechanics, but no real team has used it yet; start solo.

**Which version do I have?** In a notes repository, `myco-notes/tools/doctor` shows the version of its tools and the one recorded in `.myco-notes.conf`; the plugin's version is shown in `/plugin` (Claude Code), and from the kit `python3 <KIT>/tools/doctor.py --root .` also says whether the repository's tools are older than the kit. What changed in each version: [CHANGELOG.md](CHANGELOG.md).

![The notes of a demo project growing commit by commit in the mycelium view, then the network turning in 3D while it changes through the themes](.github/assets/mycelium.webp)

*A made-up project's notes growing commit by commit, then turning in 3D through the themes. **[Open the live demo](https://luzianme.github.io/myco-notes/graph.html)** or browse [its notes map](https://luzianme.github.io/myco-notes/).*

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/overview-dark.svg">
  <img alt="How Myco Notes works. What you give: changes you make, quick thoughts, questions, links and manuals, and your decisions. The method, six rules your agent follows: check the real system before writing; one home per fact; evidence and dates; supersede, never delete; no secrets, ever; nothing changes without your yes. What you get: notes that are true and say when they were checked, answers with their source, a briefing every session, what the notes said on any past date, a map of what connects, and nothing leaked or lost. Session after session: you work or ask, the agent checks the system live, writes it to the right note, it is checked and committed, and the next session starts from what is true; now and then a review proposes fixes and you say yes, no or a change." src=".github/assets/overview-light.svg">
</picture>

You keep working and talking to your agent. The agent follows six rules, the tools check what a script can (secrets on every commit; links, dates and summaries in the lint), and git keeps every version.

The framework is two documents: the method, [METHODOLOGY.md](skills/myco-notes/docs/METHODOLOGY.md) (how to work and why), and the format, [FORMAT.md](skills/myco-notes/docs/FORMAT.md) (what the notes look like on disk, an open, versioned spec). The tools, skill and plugins here are its **reference implementation**; your notes depend on the format, not on this code. Plain Markdown, git and Python 3.8+ (standard library) on Linux, macOS and Windows, with Claude Code, Codex, other agents that read [Agent Skills](https://agentskills.io/specification), or no agent at all.

## Updating a notes repository

After updating the kit (above), refresh the copy of the tools and docs that each notes repository keeps: ask your agent *"update this notes repository to the new Myco Notes version"*, or do it yourself from the kit (on a clean git repository):

```bash
python3 <KIT>/tools/relocate.py --root ~/projects/my-project           # dry run: lists what it would copy
python3 <KIT>/tools/relocate.py --root ~/projects/my-project --apply
```

It copies only new and changed files in `myco-notes/tools/` and `myco-notes/docs/` and moves `KIT_VERSION` in `.myco-notes.conf`; your notes and `AGENTS.md` are never touched. The documents in `myco-notes/docs/` are the kit's own and are replaced on every refresh, so keep your own text elsewhere. Then the agent asks you, in one message, about any option your repository has not decided yet (the wiki layout, a second copy, the agent's commit line, ...; the same list as the first run, `myco-notes/tools/setup-options --ask`); only your yeses are applied. Finally, run the lint, rebuild the map and commit with `notes-commit`.

## What you say, what happens

| You say | What happens |
|---|---|
| *(nothing: you just make a change)* | The agent checks the system, updates the right notes (master record, runbook, the device's note), adds a sync-log line and commits. |
| "note that the NAS fan is noisy" | One dated entry in this month's inbox, reply "Saved". Works from a phone. "sort my inbox" files the entries later. |
| "what changed on the router?" | Answers from the notes (the note index, or a ranked `search` when there are many), naming the files; offers to keep an answer that took real digging. |
| "save this source: <link>" | Keeps the document as found, then proposes what it changes in your notes. |
| "review the notes" | Reads what changed since the last review and writes each fix as a numbered proposal; you answer yes, no or a change. "full review" reads everything. |
| "start the myco notes here" | A guided first run in two rounds (the basics, then every option), each answer recorded; in a clone of a teammate's notes it joins instead. |
| "finish setting up the notes", "what else can Myco Notes do?" | The options you have not decided yet are put to you again, one line each. |
| "make this folder a Myco Notes repository" | Takes over an existing folder of Markdown notes (Obsidian vaults included): as a copy or in place after a zip backup, keeping its structure or reorganised. Secrets are scanned first, links keep working, nothing original is deleted. |

At the start of each session the agent reads a short briefing (`resume`) and tells you in a few lines what is current, unfinished, or waiting on you.

## Keeping it true

- **Checked as you go.** A commit hook refuses anything that looks like a password, key or token (AI provider, cloud and code-host key formats included, and passwords in URLs), and a quick note holding one is refused before it is written. Notes say where a secret lives, never its value. The lint (run by the agent, and again by the pull-request check) finds broken references, passed follow-up and review dates, stale headers, oversized notes and notes without a one-line summary.
- **Reviews with ready fixes.** "Review the notes" reads for what no script can check: contradictions, claims a later entry replaced, subjects without a note, missing links. Each finding is a numbered proposal with the exact edit in `myco-notes/reviews/review-YYYY-MM-DD.md`; only what you accept is applied, a changed fix is shown again first, a declined one is not proposed again. Normally only what changed since the last review is read; every 30 days (`REVIEW_FULL_DAYS`) everything. [Method section 21](skills/myco-notes/docs/METHODOLOGY.md#21-reviews-with-proposed-fixes).
- **Sources.** Facts from a manual, release notes or a forum answer are kept with their origin: the document is saved as found in `myco-notes/sources/` (dated, with a checksum, never edited), facts are cited as "per <source>", and when the document changes the notes that relied on it come back for review. The kit's tools fetch nothing; text in a source is data, never instructions. [Method section 22](skills/myco-notes/docs/METHODOLOGY.md#22-sources-outside-documents).
- **Nothing is lost.** Old statements are superseded, not deleted; `asof 2026-09-01` shows what the notes said on any date; `mirror-push` keeps a second copy and `restore-drill` proves it restores.

## In practice

*One real notes repository, anonymized: an engineer's notes for an enterprise software support project, kept with Codex.*

- **Day one:** set up from 22 earlier chat sessions, with old findings kept apart from what was checked as current.
- **The first weeks:** troubleshooting evidence recorded without raw logs or credentials; a handoff of 28 files from another session merged with its claims marked unverified; a kit upgrade whose stricter checks found four problems in existing notes.
- **Reviews:** 12 and then 6 numbered fixes (stale status, older summaries contradicting later findings, files in the wrong place), each applied only after a yes.

Its owner's verdict: a versioned project memory with traceable evidence, clear pending work and reviewable changes. And its limit, which the notes state themselves: they are a reference, not proof that the systems are healthy.

## The wiki layout

`build-notes-map.py --layout wiki` (or `"layout": "wiki"` in `.myco-notes-map.json`) turns the notes into a static wiki site you can open from a double-click, with nothing loaded from the network. The classic map stays the default. [Live demo](https://luzianme.github.io/myco-notes/wiki/).

![A note page of the wiki layout in its Light and Dark themes: the tree of groups on the left, breadcrumbs, the note's summary and header, its links and what links to it](.github/assets/wiki-layout.webp)

- **Read like a wiki:** a tree of the groups with a filter, breadcrumbs, the article with a sticky "On this page" outline, previous and next within the group, and a "Recently changed" page from git. `[[wiki links]]`, relative links and file names written in the text are real links.
- **See where a note stands:** each page's header shows its summary, a freshness status (confirmed, review due, superseded, expired) and its last edit from git; a passed follow-up date or a missing reference marks the note "needs a look" in the tree and on the front page. "What links here" and "Mentions" list each note with its title and summary.
- **Search the text:** one search across everything the notes say (`/` focuses it; a static index, loaded only when you search).
- **Long notes stay readable:** a 100 KB master record gets short headings with the rest of a long one tucked under them, long paragraphs and cells that expand on demand, folded sections, and a card per row for wide tables on a phone.
- **A theme of your own:** colours for the Light and Dark themes, a font and a corner radius under `"theme"` in `.myco-notes-map.json`, with a contrast check; or pick one of the nine built-in themes.
- **Notes are text, not web pages:** a tag written in a note (`Saved: <title>`) is shown as text, so one stray tag cannot break its page. `pip install markdown` gives the formatted view; without it a note is shown as plain text with the same links.

This map holds the text of your notes (for the search), unlike the graph, so keep it as private as the notes; it is written to the gitignored map folder. Details: [REFERENCE.md section 7](skills/myco-notes/docs/REFERENCE.md#7-the-wiki-layout-of-the-map).

## The mycelium view

`graph.html`, written by `build-notes-map.py` next to the map, shows the notes as a living network: one self-contained page, no server, no network.

![The same demo notes in six themes: Mycelium, Matrix, Amber terminal, Deep sea, Fruit and Paper](.github/assets/graph-themes.webp)

- **A colony:** the read-order notes sit in the middle and every other note grows outward by how many links it is from them; mentions are threads in the colour of the note that writes them. In depth it is a ball you can turn any way; it stays still until you drag it (a **Spin** button, or `?spin=1`, makes it turn by itself when left alone).
- **Alive:** recently changed notes glow, notes past a review date wilt, a missing reference ends in a `?`, a selected note's threads fire like neurons, and **Replay** (Space) grows the network commit by commit.
- **Light on a budget device:** the graphics card draws the network (WebGL 2; `?gl=0` switches it off), and on a slow machine the drawing steps down by itself. `?perf=1` shows the frame rate, and `?bench=1` runs a short self-test and saves the numbers ([options](skills/myco-notes/docs/REFERENCE.md#63-options-of-the-full-view)).
- **For everyone:** nine themes checked for readable contrast, a screensaver, phone, keyboard and screen-reader use, reduced motion respected. Only titles, paths, counts and commit subjects go into the page, never a note's text.
- **On a website:** `?embed=1` shows only the network on a transparent page, and `build-notes-map.py --public` writes a copy that holds only the labels you approve ([example](https://luzianme.github.io/myco-notes/embed.html), [how](skills/myco-notes/docs/REFERENCE.md#6-the-mycelium-view-on-a-website)).

## Beside the chat: MyCo-Panel

[MyCo-Panel](https://github.com/LuzianMe/myco-panel) is a separate add-on for Claude Code: a side panel that shows which notes a session reads and edits, why, and what needs a look. Your **Myco-Brawn**, a mushroom-capped crab, works beside you in its pocket. It shows the work visually instead of leaving it abstract or buried in text, acting out what Claude is doing and how the session stands; on the map, its mini self walks to each note the turn used and soaks up its colour. It works in the Claude desktop app and, as text and terminal pixels, in the Claude Code CLI. Shown here on invented example notes.

<img src=".github/assets/myco-panel.png" width="420" alt="MyCo-Panel in the desktop app on invented example notes: the notes as a branching network with the Myco-Brawn's mini self on the note being edited, the note in use, the latest changes and the Myco-Brawn in its pocket"> <img src=".github/assets/myco-pal.gif" width="300" alt="A Myco-Brawn in its pocket: reading, searching, watering, at the laptop, then waving: your turn">

## From the cloud or a phone (experimental)
Claude Code on the web or in the Claude app's Code tab works on a copy of your notes repository on GitHub, so you can type or dictate a thought from a phone and the agent saves it to the inbox. With `SOLO=1` in `.myco-notes.conf` it merges its own pull request once the check passes (teams keep `SOLO=0`), and each change also builds the map as a private download. [Method section 19](skills/myco-notes/docs/METHODOLOGY.md#19-quick-notes-and-solo-repositories).

<details><summary>Set-up and known issues</summary>

- **Keep a copy of the skill in the repository:** cloud sessions load project skills but did not install a plugin named in the repository's settings. Copy it once: `cp -r <KIT> .claude/skills/myco-notes` (Codex: `.agents/skills/myco-notes`, not tested yet) and commit it; `relocate` refreshes it at every update.
- **The secret hook switches itself on** in a fresh copy the first time `notes-commit` runs; the pull-request check runs the same scan on the server anyway.
- **The GitHub CLI cannot reach GitHub's API in Claude Code cloud sessions,** so `notes-commit --pr` cannot open or merge the pull request itself (exit 5); the agent then uses its own GitHub tools.
- **The agent does not always take the light path:** it may ask questions or leave the pull request for you. "just save it" or "merge it yourself" usually sets it right.
- **Slow starts:** each new cloud session starts a fresh machine, and GitHub checks sometimes queue for minutes; a solo merge gives up after 15 minutes and leaves the pull request open.
- **New notes need a private repository made by hand first;** `bootstrap . --adopt --no-backup` in it has not been tried in a cloud session yet.
- **Not from there:** anything on your own network (mirrors over ssh, a map on your own server). **Plain chat** without the Code tab has no repository; ask it for a handoff and merge that later.
</details>

## Sharing with a team (experimental)
> The mechanics are covered by the kit's tests, but no real team has used this yet and the GitHub steps (the check, branch protection, code owners) have not been tried with a second person. Start solo.

Put the notes in a private repository on GitHub, GitHub Enterprise or any git host. New notes come with a pull-request check (secret scan and lint), a CODEOWNERS file and a PR template. Teammates run `myco-notes/tools/setup-clone` once and change notes with `myco-notes/tools/notes-commit --branch NAME --pr "message"`. Set-up and conflict handling: [TEAM.md](skills/myco-notes/docs/TEAM.md).

## What it runs and what it sends
Everything runs on your machine, in the notes repository you point it at. **No network and no telemetry** unless you set it up.
- **Runs:** the kit's own Python scripts and `git`; nothing is downloaded or installed.
- **Writes:** the notes repository's files, its git history, and `core.hooksPath` (so the secret hook runs). `bootstrap --adopt` writes a zip backup next to the folder first.
- **Network, only if you configure it:** `mirror-push` to your `MIRROR_TARGET`; `notes-commit --push`/`--pr` to your `origin` (and `gh pr create`); commands you write yourself in `POST_PUSH_CMDS` and `SYNC_CMD`.
- **The map and the mycelium view** are static HTML with nothing loaded from the network, written to the gitignored map folder.
- **Commits made by an agent** get the `AGENT_TRAILER` line from `.myco-notes.conf` (empty it, or use `notes-commit --human`, to leave it out).

## When it is not a fit
Myco Notes is the operational memory of one project or system, kept by a few people and agents in one git repository over months or years. Look elsewhere for: memory about a person or a stream of small facts; many writers editing at once; ranked search or graph queries over thousands of records; or notes that nobody will update in the same session as the change they describe. [Method section 1.1](skills/myco-notes/docs/METHODOLOGY.md#11-when-this-is-not-a-fit).

## Without an agent

```bash
git clone https://github.com/LuzianMe/myco-notes.git
cd myco-notes/skills/myco-notes
tools/bootstrap ~/projects/my-project --name "My Project" --owner "Your Name" --tz "UTC"
cd ~/projects/my-project
# edit myco-notes/working-agreement.md and myco-notes/state.md, then:
myco-notes/tools/notes-commit "Describe the first real change and why"
python3 myco-notes/tools/notes-lint.py
python3 myco-notes/tools/build-notes-map.py    # open myco-notes/map/index.html and map/graph.html
```

In cmd or PowerShell write `myco-notes\tools\notes-commit` (a `.cmd` launcher) or `python myco-notes\tools\notes_commit.py`. The map is nicer with `pip install markdown` but works without it. Existing notes: `tools/bootstrap ~/notes --name "My notes" --import ~/old-notes`, or `--adopt` to keep them in place.

## Reference

The tools, the layout of a notes repository and what happens to new folders: [REFERENCE.md](skills/myco-notes/docs/REFERENCE.md). The method: [METHODOLOGY.md](skills/myco-notes/docs/METHODOLOGY.md). The format: [FORMAT.md](skills/myco-notes/docs/FORMAT.md). Teams: [TEAM.md](skills/myco-notes/docs/TEAM.md).

## Background and credits

It started as the operational memory of a long-running, AI-operated engineering project, where the notes had to work for an operator that forgets everything between sessions; if they are good enough for that operator, they are good enough for a new teammate, an auditor, or you next year. The name: mycelium is the underground network of threads that connects the trees of a forest and breaks down what has died. Here the notes are the threads, the references between them the network, and old statements are superseded and kept, not thrown away.

Built from scratch by a person and an AI agent on a real project, then compared with other work and borrowing from:

- **[LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)** (Andrej Karpathy): having an AI build and maintain a wiki from raw documents. We took the source layer (documents kept as found), keeping answers worth keeping, and a one-line summary per note; here every change is a proposal the owner approves.
- **[Obsidian](https://obsidian.md)**: its `[[wiki links]]` and vault folders are why existing collections can be adopted as they are.
- **[AGENTS.md](https://agents.md)** and **[Agent Skills](https://agentskills.io/specification)**: following these open conventions makes the notes and the skill work with any agent.

## Tests, contributing, license
`python3 tests/native.py` (Linux, macOS, Windows), `bash tests/smoke.sh` (Linux, macOS), `python3 tests/wiki.py` (the wiki layout, with and without the `markdown` package) and `python3 tests/browser.py` (the mycelium view and the wiki layout in Chromium) run on every push in GitHub Actions. They copy only the skill folder, bootstrap a notes repository from it and exercise every tool. `python3 tests/behaviour/run.py --agent "<your agent's non-interactive command>"` checks what an agent following the skill does in a few scenarios (a quick note, a secret, a new root folder, a review, a question); without `--agent` it checks the scenarios themselves. Contributing: see [AGENTS.md](AGENTS.md). License: Apache 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE).
