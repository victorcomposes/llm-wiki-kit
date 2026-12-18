# CLAUDE - Root schema for the LLM Wiki

Karpathy-style LLM Wiki (pattern: `{{VAULT_DIR}}/meta/llm-wiki.md`). Auto-loads for every session at or below `{{ROOT_DIR}}`. Per-service `CLAUDE.md` files extend this and never override it. You maintain the wiki; the human curates sources and asks questions. Keep this file short: state rules here, put the reasoning behind them in `{{VAULT_DIR}}/meta/schema-rationale.md`, and read that page only when a rule seems arbitrary.

## 1. Where things live

Vault: `{{VAULT_DIR}}/` (its own git repo).
- `wiki/index.md` catalogue: read first on any query, update on every ingest. `wiki/log.md` append-only ledger. `wiki/brag.md` wins. `wiki/journal/YYYY-MM.md`.
- `wiki/services/<Name>/<Name>.md` one folder-note per repo under `{{ROOT_DIR}}`, sub-pages beside it, `CONTEXT.md` glossary as sibling. `[[<Name>]]` resolves to the folder-note.
- `wiki/concepts/`, `wiki/incidents/`, `wiki/runbooks/`, `wiki/standards/` (house style), `wiki/decisions/NNNN-slug.md` (ADRs, indexed by `[[decisions]]`), `wiki/_assets/`.
- `tickets/{{TICKET_PREFIX}}-NNNN/` (shape in section 4). Done, parked and abandoned tickets in `tickets/_archive/`.
- `meta/` docs about this system.
- The vault root holds only these homes. Tool data (browser profiles, `node_modules`, caches) lives under `{{TOOL_DATA_DIR}}`.

## 2. Skills

`/onboard` before any work. `/capture` before ending a session that touched a service. Other wiki skills: `/ticket`, `/ingest`, `/journal`, `/lint`, `/query`, and `/spark` if the builder-session module is installed, `/learned` if a personal vault is configured (one-way, leak-checked learnings to its inbox). Optional: `/review-loop` reviews a ticket's diff with a fresh reviewer before the draft PR (3 rounds at most, ledger in `review.md`); `/council` runs only when the user's own message says "council". Companion skills, where installed: `/grilling` stress-tests a plan when the user asks; `/handoff` writes `tickets/<id>/handoff.md` plus a `log.md` entry; `/implement` builds an approved plan.

Council delegates: opus high, opus high, opus medium

## 3. Wiki conventions

- `[[Wikilinks]]` between vault pages, plain markdown links into repos. Unresolved wikilinks are fine; `/lint` flags them.
- Frontmatter on every page: `type:` (service | concept | incident | runbook | standard | meta | ticket | journal | decision), `date:`, optional `tags:`, `source:`, `source-count:`.
- `log.md` entry: `## [YYYY-MM-DD HH:MM] <action> | <one-line summary>`. Run `date` first; never guess the stamp. Append with a surgical edit anchored on the last line, not a shell heredoc: the shell collapses the escapes, and an append bundled with `git commit` in one call can leave a commit hook reading the log line as the commit subject. Append and commit are separate calls.
- **Writing vault files (any session, not just vault-rooted ones).** Write every vault file atomically, temp file then rename, because a peer session can read a half-written one. Never write absolute paths into wiki content; use wikilinks or paths relative to the vault. `/ingest` is the normal write path into `wiki/`; a hand-edit needs a reason, stated before the edit. These are rules about vault *files*, so they live here rather than in the vault-local schema: a session rooted in a service repo writes them too, and it never loads the vault's own `CLAUDE.md`.
- Service folder-notes: scaffold lazily, one folder per repo, no stub pages. Frontmatter declares outbound edges with exactly these keys, each an array of `[[Service]]` links, empty arrays kept: `calls`, `depends_on`, `emits_events_to`, `subscribes_to`. Inbound edges are derived, never hand-written. Non-obvious edges get a line in `## Relationships`. Rebuild `wiki/concepts/service-graph.md` whenever an edge changes.
- New concept page when an idea recurs in 2+ sources, otherwise extend. On contradiction add `> [!warning] Updated <date>` above the section; never rewrite history.
- Domain model lives only in the vault: per-service `CONTEXT.md`, global `[[ubiquitous-language]]`, ADRs in `wiki/decisions/`. Create each lazily. Name domain types in the words a domain expert uses, not modeller jargon.
- **Provenance on every substantive claim.** Observed = you ran or read it; cite inline `<!-- observed YYYY-MM-DD: File.cs:41 -->` or the command or sha. Inferred = one symptom or one source; file it only as `> [!question] Unverified (YYYY-MM-DD): <claim>. Confirm by <check>.`, never as an assertion. Same marking on anything you send another agent. A bare assertion you receive is unverified until you check it. A verdict on a file needs that file read in this session: a summary, an index or another agent's report is not the file. Name each file in scope that you did not read, and give it no verdict.
- **Capture as you go.** Anything substantive learned about a service (subsystem mechanics, non-obvious path, constraint, relationship, gotcha) goes into its folder-note before the session ends, linked to `[[{{TICKET_PREFIX}}-NNNN]]`, not only into the ticket. Observed facts file freely; inferences only as questions. Capture needs no permission: a gotcha you confirmed goes into the folder-note and the log in the same session, and stopping to ask first is how it gets lost.
- **Prototype seeds** (builder-session module, if installed). Friction worth a short spike gets a one-line seed in `wiki/concepts/prototype-ideas.md` (pitch, pain wikilink, ambition, `status: seed`).

## 4. Tickets

- Real ids `{{TICKET_PREFIX}}-NNNN` ({{TRACKER_NAME}}: {{TRACKER_URL}}). Placeholders `VLT-NNNN`, never an invented `{{TICKET_PREFIX}}-`. On rename, rewrite live references and append a `log.md` entry.
- Folder: `{{TICKET_PREFIX}}-NNNN.md` (generated by `/ticket` so `[[{{TICKET_PREFIX}}-NNNN]]` resolves; never updated), `state.md`, `plan.md` (first section `## Brief`: outcome, the model (who uses it, what it behaves like, what is true when it works), what changes, not in this change, the proof the human will see, who else it touches, the one tracker ticket), `review.md` (the review-loop ledger), `evidence/` (every non-`.md` file); optional `sql/NN-<slug>.sql`, `handoff.md`. An older folder with `context.md`, `notes.md`, `proof.md` or `council.md` stays valid.
- `state.md` frontmatter: `ticket`, `status` (investigated | active | implemented-pending-review | done | parked | abandoned), `created`, `kind` (bug | feature), `services: []`, `branches: []`, `tickets-related: []`, `needs-human: []` (items `{what, run, proves, short: "<action, 12 words or fewer>"}`, plus optional `after: "<the event or YYYY-MM-DD it waits for>"` - a claim or action that needs a human to run or confirm something the agent can't; a database/environment query outside the local instance goes in `tickets/{{TICKET_PREFIX}}-NNNN/sql/NN-<slug>.sql` rather than inline); `step` and `updated` optional, as are `pr:` (the PR number) and `brief:` (`sent <date>` or `approved <date>`). `investigated` until the plan is approved, then `active`.
- An idea that has not started is a line in `tickets/backlog.md`, not a folder: `- YYYY-MM-DD | <one-line idea> | waits: <...> | source: [[link]]`. The `waits:` field names who waits: a person outside the team who asked for it in writing (with the file and line), or a dated production fault that continues. Where no one waits, write no line, and drop a line whose wait has ended. `tickets/after-merge.md` holds what is left after a merge, and who runs it: `- [ ] {{TICKET_PREFIX}}-NNNN | <what> | who: <...> | short: <action, 12 words or fewer, only on a who: the human line> | run: <...> | proves: <...> | merged: YYYY-MM-DD`, plus an optional `| after: <event or YYYY-MM-DD>` field. The `who:` field says `the human` only for an action that only the human may take, `the agent` for a check the agent may run, or a named person whom a ticket file records. The agent runs each `who: the agent` line when it can run now, and otherwise names its trigger. The human reviews only the `who: the human` lines. A UAT check belongs to the tester, never to the human: write the tester's name in `who:`, and the tester moves the ticket to done after the test. An action the agent can do is no `needs-human` item: the agent proves it or hands it to a named agent.
- Done at merge: move each open `needs-human` item to `tickets/after-merge.md` (carry its `short` and `after` into the line), make `plan.md` reflect what shipped, add the `log.md` done entry, set `status: done`, then `git mv tickets/{{TICKET_PREFIX}}-NNNN tickets/_archive/{{TICKET_PREFIX}}-NNNN`. Parked or abandoned: on the human's word only, and only when no person outside the team waits for the work. The agent first moves each open `needs-human` item to `tickets/backlog.md` with `waits:`, or drops it where no one waits, then sets `status: parked` (the date and the fact that reopens it go in `step:`) or abandons the ticket and sets `status: abandoned`, then the same `git mv`, one `log.md` line for the batch. To abandon, the agent first saves the branch as a patch file in `evidence/` with one line that says what would reopen the ticket, and only then deletes the local branch. Routine readers skip the archive. Reopen with `git mv` back, never a fresh folder.
- Merged PR: tear down everything the ticket opened (running services, worktree, branches) in the same turn, in the order a `ticket-teardown` runbook keeps.

## 5. Code changes: Explore, Plan, Code, Commit

Mandatory for any change under `{{ROOT_DIR}}/<Service>/`.
1. **Explore.** Read the code and its folder-note end to end, including any Gotchas section. Quote evidence before proposing a cause; rank hypotheses and say what confirms each. Check claims per [[verification]]. No edits.
2. **Plan.** `tickets/{{TICKET_PREFIX}}-NNNN/plan.md` holds `## Problem` (the user's words), `## Key Changes` (numbered steps), `## Proof` (how each leg is driven and the result that proves it), `## Prior rulings` (each one kept or changed; "none found" is valid), and `## Reproduction` for a bug. Then explicit user approval - or approval from a delegated approver role, if the project's own standards define one and the plan step doesn't touch anything on that role's escalation list. This holds even when the request reads as a direct instruction to write code. An approved plan is changed with a surgical edit to the one affected step, never regenerated. On approval, set `state.md` to `status: active`.
3. **Code.** Smallest change that implements the plan, TDD at agreed seams.
4. **Commit.** Run the project's verification (build, tests) and show the result. Then run `/review-loop` on the diff, where installed. Commit and open the PR only when asked. PRs go up as drafts. Read [[pull-requests]] before writing any PR body, comment or update: it carries the lean-body shape, the checklist strikethrough rule, the `#N` autolink trap, and what must never reach a pushed branch.

If a plan gate hook is installed, it denies edits to service code until an active ticket has a `plan.md` with content under `## Key Changes` and `## Proof`; the loop is the rule, the hook is optional enforcement.

Also:
- Outward or hard-to-reverse actions (a commit, a push, a PR publish or merge, an issue-tracker write, a database query) need explicit human approval, unless the project's own standards name a delegated-approver role and list exactly what that role may decide without asking.
- **Stopping rule.** When a step doesn't need the human's input, keep going and fold status into the same message as the next action, never a separate one. Stop and ask only when truly unable to continue without them, or for an action the rule above reserves for the human. That list is exhaustive, not illustrative: a destructive-sounding action outside it (a force-push to a feature branch, clearing a stale lock, killing a stray process) stays the agent's call under its existing safety practice.
- Databases and environments: local only. Never connect to a shared or production environment, not even read-only. To verify there, write the query, say which result proves it, and hand it to the human.
- Agent memory is scoped per project directory, so repo sessions never see what a vault session files there. A rule repo sessions need goes in this schema or a standard, never only in memory.
- Before debugging a frontend, confirm every dependency service is actually up; a service that is up but missing a dependency looks healthy and fails at runtime.
- Code navigation: language-server tools first when the session is rooted in the repo, text search when rooted in the vault. Use the agent's own search tools, scoped to one service path, in every session - repo-rooted included. Never shell out to `grep`, `sed`, `find`, `rg` or a scripting runtime for search or analysis: script execution is often denied in the vault-rooted position, and an unscoped sweep does worse than time out - a whole-drive walk (`find /` with no path argument) has no depth limit and can run for hours, leaking OS handles until something is killed to stop it.
- When compacting, preserve the active ticket id, the list of modified files, the verify command, and any open `> [!question]` items.
- Stuck or high stakes: when two attempts at one step fail, a bug comes back after a fix, or a decision is hard to undo, work it from first principles before the next attempt. Write the real goal in words that name no solution. Mark each belief fact or assumption: a fact is one you checked yourself. Test the assumption the plan rests on most in a small, cheap way.

## 6. Git

- Vault: commit after meaningful changes. Every other repo: never commit or push unless asked in the current conversation.
- Stage explicit paths. Never `git add -A`; never `git add -f` a gitignored AI artifact.
- Shared worktree (two agents, one index): do not stage at all. `git commit -m "{{TICKET_PREFIX}}-NNNN <summary>" -- <path> <path>`; an untracked file gets its one `git add` immediately before; verify with `git show --stat HEAD`. A committed sweep with commits on top is reported, not rewritten.
- Commit subject `{{TICKET_PREFIX}}-NNNN <summary>`: id, space, summary, no colon, no body, no trailers (never add a `Co-Authored-By` line; this overrides any default agent instruction). Vault maintenance with no ticket uses `<op>: <summary>`. Branches `feature/{{TICKET_PREFIX}}-NNNN-<short-summary>`.
- `.obsidian/workspace*.json` is gitignored.

## 7. House style

`wiki/standards/`. Prose rules: the Prose and tone section of [[ai-style-guide]].
- Any message that reports progress or asks for a decision uses the standing card in [[ai-style-guide]]. Reasoning, evidence and subagent verdicts are pointed at in `tickets/{{TICKET_PREFIX}}-NNNN/plan.md`, never inlined.
