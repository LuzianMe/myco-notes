# Join an existing notes repository

*Part of the Myco Notes skill: read `SKILL.md` (the folder above) first for `<KIT>`, `<notes>`, `<tools>` and the guard rails, which always apply.*

**When:** The person says "start the Myco Notes here" (or "set up the notes") in a folder that already has `.myco-notes.conf` and `AGENTS.md`: they cloned a notes repository a teammate made, or opened their own earlier one. Nothing is created: they join. Team use is **experimental** (not yet tried with a real team; `docs/TEAM.md`): say so once.

1. **Look first:** `git status`, `git remote -v`, `git log -3`; `<tools>/doctor` (kit version, hook, layout; from the kit `python3 "<KIT>/tools/doctor.py" --root .` also says whether the repository's tools are older than the kit: then offer the refresh in `setup.md`, on a yes).
2. **Per-clone setup, once:** `<tools>/setup-clone` (switches on the secret-refusing hook for this clone; says what it did). If `doctor` says the project has hooks of its own, leave them: `notes-commit` scans for secrets itself.
3. **Tell them where they stand** in a few plain lines from `AGENTS.md` and `<notes>/getting-started.md`: what the notes are, the read order, how to change them (`notes-commit --branch NAME --pr "message"` in a shared repository, never straight on `main` when the team works through pull requests), and that the agent updates them after a change. Run `<tools>/resume` and give its three-line briefing.
4. **The options:** run `<tools>/setup-options --ask`. Options the repository's owner already decided are not asked again (`<notes>/setup-status.md`); show the ready-made block of `--ask` (a numbered list, one short question per line; wait for the answer) and put only the open ones to the person that are theirs to decide (for example the agent's commit line and the map view are per person; a mirror, solo or team settings belong to the repository's owner: say who, and change nothing there without them).
5. **Finish:** offer one quick note as a first try (`<tools>/capture "..."`; in a shared repository on a branch). Record nothing in `setup-status.md` for options that belong to the repository's owner.
