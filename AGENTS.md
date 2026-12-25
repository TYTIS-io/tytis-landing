# Agent instructions

Read this file before any work. The pipeline is [standards/ORCHESTRATION.md](standards/ORCHESTRATION.md). Coding rules are [standards/ENGINEERING_STANDARDS.md](standards/ENGINEERING_STANDARDS.md). Proof is [standards/COMPLETION_AND_PROOF.md](standards/COMPLETION_AND_PROOF.md). `CLAUDE.md` only points here.

## Daily worker checklist

1. **Look before you start.** Check open issues, pull requests, and branches. Do not revert work you did not make.
2. **Claim before you work.** Take an unassigned `ready` issue, self-assign it, add `in-progress`, and comment `Claimed by <agent>.`
3. **One branch per issue**, named `<N>-<slug>`, cut from the latest working branch named in the repo overlay.
4. **Stay in the issue's files.** Write the code and the tests.
5. **Local checks before pushing.** Run `just check`, `python3 scripts/check_invariants.py`, and the tests the change needs.
6. **Small pull requests.** The body says `Closes #N` or `Refs #N` and shows Done-when proof.
7. **Repair inside the cap.** One initial attempt, up to three repairs, then hand off. Do not weaken a check.
8. **Secrets.** Name the variable, never its value. Never read, print, or commit `.env`.

## Rule to enforcement

| Rule | Enforcement |
| :--- | :--- |
| Format, lint, types | Overlay below; this repo is static HTML/JS with no TypeScript project |
| Repo invariants | `scripts/check_invariants.py` |
| Secrets | Gitleaks in `pr-checks.yml` plus the public-repo secret rules below |
| Do not weaken checks | Check-weakening guard in `pr-checks.yml` |
| Done means proven | Pull request template + [standards/COMPLETION_AND_PROOF.md](standards/COMPLETION_AND_PROOF.md) |
| Product rules that a grep can catch | Add them to `scripts/check_invariants.py` |

## Product contract

This repository is the public TYTIS marketing site. The live page is `redesign/`. `npm run build` copies `redesign/` and `public/` into `dist/`. The earlier React site in `src/` is not the live page.

Rules that never bend:

- Do not change live landing copy, layout, privacy page, or Netlify publish config unless the issue asks for that change.
- This site does not connect to incident stores, cameras, customer data, or the running TYTIS product.
- Public config in `redesign/config.js` may hold only the public Loops form id (`loopsFormId`) and the PostHog project key that starts with `phc_`. Never put a Loops API key, a PostHog personal API key, or any other private token in this repo.

## Repo overrides

- Branch model: `main` only. Pull requests target `main`. There is no `develop` / `prod` split.
- Working branch: `main`.
- Static build: `npm run build`, output `dist/`.
- Deploy: Netlify auto-publishes from `main` (`netlify.toml`: `npm run build`, publish `dist`).
- Type checker: none. This is a Node/static repo, not a TypeScript or Python package. Skip Pyright, mypy, ruff, and `tsc` unless those tools are later configured.
- Local proof: `just check` runs invariant checks, `npm run build`, and the telemetry validator self-test.
- Public-repo secrets: only the public `loopsFormId` and PostHog `phc_` key belong in `redesign/config.js`. API keys and private tokens stay out of git.
- Area labels: `landing`, `docs`, `harness`.
