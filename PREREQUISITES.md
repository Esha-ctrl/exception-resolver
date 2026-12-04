# Prerequisites

Tools you need on your machine before running `exception-resolver` locally.
Python packages are **not** listed here: they live in `pyproject.toml` and are installed by `uv sync`.

| Tool | Minimum version | Used for | Install (Windows, winget) | Check |
|---|---|---|---|---|
| Docker Desktop (with Compose v2, WSL 2 backend) | Docker 27+, Compose 2.20+ | Odoo 18.0 + PostgreSQL 16 | `winget install Docker.DockerDesktop` | `docker info` (engine must be running) |
| Git | 2.40+ | version control | `winget install Git.Git` | `git --version` |
| GitHub CLI | 2.40+ | creating the repo, CI, PRs | `winget install GitHub.cli` then `gh auth login` | `gh auth status` |
| uv | 0.5+ | Python env and dependencies | `winget install astral-sh.uv` | `uv --version` |
| Python | 3.12.x | agents, API, evals | `uv python install 3.12` | `python --version` |
| GNU Make | 4.x | `make up`, `make seed`, `make test`, ... | `winget install ezwinports.make` | `make --version` |
| Node.js (LTS) + npm | Node 20+ | approval UI (Vite + React + TS), from M5 | `winget install OpenJS.NodeJS.LTS` | `node --version` |

macOS/Linux: install the same tools with your package manager (`brew install ...` / `apt install ...`); `make` is usually preinstalled.

## After installing

1. Open a **new** terminal so the updated `PATH` is picked up.
2. Start Docker Desktop and wait for "Engine running".
3. Run the checks in the table above.

## Versions verified on the author's machine (2026-12-04)

Docker 29.10.1, Docker Compose v5.8.1, git 2.55.0, gh 2.106.1, uv 0.13.12,
Python 3.12.10, GNU Make 4.4.1, Node v26.14.0, npm 11.21.3.
