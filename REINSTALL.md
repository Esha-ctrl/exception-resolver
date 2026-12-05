# Reinstalling on a new machine

How to get from an empty machine to a running system, and what is safe to delete from an old one.

## What is in git and what is not

| Thing | Where it lives | Lost if the machine is wiped? |
|---|---|---|
| All code, tests, docs, CI | this repo | no |
| Eval results (`results/*.json`, `*.cases.jsonl`, `REPORT.md`) | this repo | no |
| Replay demo (`replay/`) | this repo, served by GitHub Pages | no |
| Labels, grading sheet, judge review keys | this repo (`evals/data/`, `docs/`) | no |
| Langfuse traces | Langfuse Cloud (EU), in the project's account | no |
| `.env` with the API keys | the machine only (git-ignored) | **yes**: save the keys somewhere safe first, or create new ones |
| Odoo and app database data | Docker volumes on the machine | yes, but `make up && make seed` rebuilds the same seed data |
| `.venv/`, `ui/node_modules/`, `ui/dist/` | the machine only | yes, rebuilt by `make install` / `make ui-install` |

Every reported number comes from `results/`, which is in git, so nothing needs to be re-run to keep the README true.

## 1. Install the tools

See [PREREQUISITES.md](PREREQUISITES.md): Docker Desktop, Git, GitHub CLI, uv, Python 3.12, GNU Make, Node.js. On Windows they all install with `winget`. Open a new terminal afterwards and start Docker Desktop.

## 2. Set up git for the account that owns the repo

Only needed if you want to commit and push.

```bash
gh auth login                       # log in as the repo owner
git config --global user.name  "Your Name"
git config --global user.email "<id>+<user>@users.noreply.github.com"
```

On a machine that also has a work identity, put these settings in a separate file and load it only for one folder instead of globally:

```ini
# ~/.gitconfig
[includeIf "gitdir/i:C:/path/to/personal/"]
    path = ~/.gitconfig-personal
```

## 3. Get the code and the keys

```bash
git clone https://github.com/Esha-ctrl/exception-resolver.git
cd exception-resolver
cp .env.example .env
```

Fill in `.env`:

- `ANTHROPIC_API_KEY`: from console.anthropic.com → API keys (needed only for runs that call the model: `make worker`, `make eval`, `make judge`).
- `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`: from the Langfuse project → Settings → API keys (optional; without them nothing is traced).
- The other values can stay as in `.env.example`.

## 4. Run it

```bash
make install        # Python deps
make up             # Odoo + Postgres in Docker (first run: a few minutes)
make seed           # deterministic seed data
make test           # all tests, no LLM calls
make ui-install     # once: UI dependencies
```

Then follow "Run it locally" in the [README](README.md): `make simulate`, `make worker`, `make api`, `make ui`. Odoo is at <http://localhost:8069> (admin / admin, local only).

Nothing needs a server for the demo: the replay page is static and works from GitHub Pages or by opening `replay/index.html`.

## Removing it from a machine

1. Check that nothing is unpushed: `git status` is clean and `git log origin/main..HEAD` is empty.
2. Save the keys from `.env` if you want to reuse them; otherwise revoke them in the Anthropic and Langfuse consoles.
3. Remove the containers and their data: `docker compose down -v` (in the repo folder).
4. Optionally free the Docker images: `docker image rm odoo:18.0-20261203 postgres:16.16`.
5. Delete the repo folder.
6. Optionally uninstall the tools (`winget uninstall ...`) and remove the git identity / includeIf settings and the `gh` login (`gh auth logout`).
