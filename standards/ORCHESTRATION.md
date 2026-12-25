# Orchestration

How work moves from a decision to a merged change. Daily worker steps live in the adopting repo's `AGENTS.md`. Coding rules live in [ENGINEERING_STANDARDS.md](ENGINEERING_STANDARDS.md). Done-when proof lives in [COMPLETION_AND_PROOF.md](COMPLETION_AND_PROOF.md).

GitHub is the shared memory between agents that cannot see each other's chats. Nothing decided only in a chat counts.

## Roles

| Role | Who | Does |
| :--- | :--- | :--- |
| Owner | The human who sets priorities | Decisions, architecture, security, product, money, and anything that weakens a check |
| Supervisor | Grok Bot (for example GOJI, or a repo bot such as TYTIS Builder) | Relays owner decisions, opens issues, reviews, and merges when the repo's merge rules allow |
| Worker | Grok Build cloud agent | Claims one `ready` issue, writes the code and the tests, opens the pull request |
| Interactive coding | Claude Code | Same `AGENTS.md` as every other worker |
| Independent review | Bugbot | Reviews every pull request against `.cursor/BUGBOT.md` |

Do not invent a separate dedicated supervisory agent. The supervisor is Grok Bot.

## Branch models

Pick one model in the repo overlay and keep it.

| Model | Working branch | Production | Use |
| :--- | :--- | :--- | :--- |
| Production | `develop` | `prod` | Repos that ship to users |
| Small / hackathon | `main` | `main` | Small or time-boxed repos |

Workers cut `<N>-<slug>` from the latest working branch. Pull requests target that working branch. A production release is a pull request from `develop` into `prod`.

## 1. Decision

Priorities come from the owner. Write each decision in the repo's decisions file and in the document it changes, in the same pull request. Record the decision, not the conversation.

## 2. Contract

State the input, the output, and what happens on failure before behaviour changes. Add the new lines and delete the stale ones in the same edit. An issue that needs this first is labeled `needs-contract`.

Before writing a module, name the library that already does the work.

## 3. Issue

Open issues with the work-item form: Goal, Blocked by, Contract lines, Files likely touched, Done when, Out of scope, Risk level. Any agent may open one. An issue is labeled `ready` once every issue in "Blocked by" is closed; whoever closes the last one adds the label. An issue that needs an owner decision gets `needs-decision` instead.

## 4. Claim and build

1. Check open pull requests and issues. Take an unassigned issue labeled `ready` and `role:engineering`, highest priority first. Skip anything `in-progress`.
2. Self-assign, add `in-progress`, and comment `Claimed by <agent>.`
3. Cut `<N>-<slug>` from the latest working branch. The agent that takes the issue writes the code and the tests.
4. Comment on the issue at each checkpoint in three lines: what is done, the evidence, what is next.
5. If you stop early, remove `in-progress`, unassign yourself, and leave a handoff comment.

One agent per issue. A small task given directly by the owner does not need an issue.

### Concurrency

- **Parallel** when the issues' "Files likely touched" do not overlap.
- **Sequential** when files overlap, when they share a contract, when they change dependency files, or when they add a migration.
- Shared contracts, dependency files, and migrations have one owner at a time.

## 5. Proof

Use the lightest check that catches the risk. The table is in [COMPLETION_AND_PROOF.md](COMPLETION_AND_PROOF.md). An agent finishing its reply is not proof.

## 6. Pull request and merge

- One concern per pull request. Fill in the pull request template. The body says `Closes #N`, or `Refs #N` when it does not finish the issue.
- Rebase on the working branch before pushing. Commits reference the issue: `fix(#N): ...`.
- Fix small review findings in the same pull request, unless the repo overlay says otherwise. Open and link an issue for a finding that cannot be fixed there.
- Bugbot reviews every pull request. Its check can finish without failing when it has findings, so read the comments.
- Merge follows the repo overlay. Privacy, security, deletion, roles, and money need the owner's approval unless the overlay records a dated exception.

## 7. Handoff

Before a pause, write down the branch, what is done, what was checked, what was not, and the next step. Put it on the issue, or on the pull request when there is no issue. Leave out secrets.

## Bounded autonomous repair

A worker may repair a failing check without waiting for a human, inside these bounds:

1. One initial attempt, then up to **3 repair attempts**.
2. Fingerprint each failure (`tool + rule + file + normalized message`). Record it on the `validation.completed` / `repair.completed` events.
3. Stop early when the same fingerprint repeats and the new commit does not change the failing files, or when two consecutive repairs leave the same fingerprint.
4. Stop when a configured time cap or cost cap is hit. Defaults: 45 minutes wall clock and the repo's usage budget. The overlay may tighten these; it may not remove them.
5. After the last allowed attempt, leave the pull request open, comment the fingerprint and what was tried, and hand off. Do not weaken the check to get green.

## Notifications

Keep noise low.

| Tier | When | Where |
| :--- | :--- | :--- |
| Quiet | Claim, checkpoint, repair retry | Issue comment, three lines |
| Normal | Pull request opened, review findings, repair exhausted | Pull request + issue |
| Urgent | Secret leak, check weakened, owner decision needed, production incident | Supervisor ping + `needs-decision` |

Do not notify on every CI retry or on a clean merge.

## Labels

A `ready` issue has exactly one priority, one area, and one role. The repo overlay names the area labels.

| Group | Labels |
| :--- | :--- |
| Priority | `P0` needed now; `P1` strong value once P0 works; `P2` stretch |
| Role | `role:engineering` a worker can do it; `role:owner` needs the owner |
| Workflow | `ready`; `in-progress`; `needs-contract`; `needs-decision` |
| Type | `bug`, `enhancement`, `documentation` |
| Later | `roadmap` kept for the plan, not being built now |

## Repo-override hooks

The adopting repo keeps a short overlay (usually `docs/ORCHESTRATION.md` or a "Repo overrides" section in `AGENTS.md`) that may set:

- Branch model (`develop`/`prod` or `main`)
- Area labels and product-facing PR blocks
- Merge rules, including dated auto-merge exceptions
- Model and effort tiers, and usage pacing
- Type checker (`Pyright` default, `mypy` when the overlay says so)
- Nit handling (fix in the same PR, or file an issue)
- Time and cost caps for repair
- Extra invariant checks

The overlay wins on those points. It does not silently drop a standard. A change to a global standard is a pull request against this harness, then a pinned sync.
