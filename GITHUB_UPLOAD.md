# Push FLOWMIND to GitHub

1. On github.com, create a new repository: **empty** (no README, no licence, no .gitignore) and **private**.
2. Unzip, then in the `flowmind` folder run one command:
   - Windows: `push_to_github.bat https://github.com/<you>/<repository>.git`
   - Linux or macOS: `./push_to_github.sh https://github.com/<you>/<repository>.git`
3. When GitHub asks for a password, give a **personal access token**, not your account password.

What the script does: makes sure the folder is a git repository, commits anything uncommitted, names the branch `main`, points `origin` at your URL and pushes the full history. It refuses to run if `.env` is tracked or if a tracked file contains something that looks like an API key.

Notes
- The repository has **no licence file**: the owner has not chosen one. Keep it private until that is decided.
- `node_modules`, `data/`, `.env` and the built `frontend/dist` are ignored and are not pushed. The CI workflow in `.github/workflows/ci.yml` will run on the first push; it has never been executed, so expect to fix it.
- The scripts were syntax-checked here but **not run against GitHub** (no account or token in this environment). The `.bat` file was never executed at all.
