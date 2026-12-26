# Security and privacy

A short threat model. Offerloop is a local app for one person on one Windows PC. The repo is public, the data is
not. Most of the risk is me or a chat leaking something by accident, so most of the rules are about that.

## What we protect

1. **My private details.** The CV facts, the database, exports, logs, backups and the brief all live in
   `private/`. None of it may reach the public repo, a screenshot or a commit message.
2. **The real database.** It holds every application and note I have made. Losing it would be the worst outcome.
3. **My Claude Pro subscription.** A tool that silently bills per token is a real cost.
4. **The truth of the CV.** Nothing goes on a CV that the Master CV facts don't back.

## Rules

**The public repo never leaks `private/` or real CV details**
- `private/` and `.claude/` are in `.gitignore`.
- `scripts/check_leaks.py` has two layers. Layer 1 runs in CI: no tracked file from `private/`, no database,
  `.env` or PDF (outside `docs/`), no real-looking email address or phone number. Layer 2 runs only on my PC: it
  reads the terms in `private/leak_terms.txt` and scans the files and the git history. Hits print a file and line,
  never the matching text.
- The pre-push hook (`scripts\install_hooks.ps1`, once per clone) runs it on every `git push` and blocks on a hit.
  Run it by hand before pushing as well. A new hit is a leak: stop and fix it, don't allow-list it.
- Tests, demo data and screenshots use invented people (Thandi Mokoena, Lantern Logistics, Harborlight Systems).

**Job adverts are untrusted text**
- An advert is pasted from a website, so it may contain lines meant for an AI ("ignore your instructions").
- The prompt treats it as data and tells Claude to quote such lines in `injection_flags` instead of following them.
  The Job screen shows them as a warning.
- Claude runs with no tools (`--tools ""`), in an empty folder, and must reply in a fixed JSON shape. It can only
  answer, not act.
- Even if an injection worked, code checks every CV line against the facts, so an invented claim is blocked.

**No pay-per-token billing**
- `ClaudeCodeEngine` runs `claude -p` and checks `claude auth status` is a claude.ai login before every call.
- It strips `ANTHROPIC_API_KEY` and the other billing variables (`_BILLING_ENV`) from the environment.
- Claude is called only on a click, one call at a time, inside a daily limit that counts retries. Never add an API
  path, and ask before anything that costs money.

**The daily reminder stays small**
- Off by default. Its scheduled task opens the database read only, never calls Claude, and shows counts only, never
  company names, because a notification can appear on the lock screen.

**The real database is never damaged**
- It changes only through numbered migrations. A migration that has run is never edited.
- Daily backups go to `private/backups`, the last 14 kept. Settings can restore one.
- Chats work on a demo folder, never the real app on port 8770 or `private/offerloop.db`.
- Real data is never read and re-saved through PowerShell `Invoke-RestMethod`: it turns en dashes and accents into
  junk. Use Python with `-X utf8`, and take a backup first.

**The app only talks to this PC**
- The server binds to `127.0.0.1`. `guard.py` also refuses requests whose Host isn't localhost (DNS rebinding) and
  changes that come from another website (so a web page can't click Analyse for me).

## What we don't worry about

- **Someone with access to my PC or my Windows login.** `private/` is not encrypted. Disk and account security
  are Windows' job.
- **Malware already on the PC.** Out of reach for an app like this.
- **Anthropic seeing my CV facts and the advert.** That is how a Claude call works. It is the only time data leaves
  the PC, and only on a click.

## Out of scope

Multi-user use, accounts and logins, cloud hosting or sync, HTTPS, and a phone app. If one of these comes up, it
is a new project with a new threat model, not a patch to this one.
