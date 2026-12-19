#!/usr/bin/env bash
# Push this repository to a new, empty, private GitHub repository.
# Usage: ./push_to_github.sh https://github.com/<you>/<repository>.git
# When GitHub asks for a password, give a personal access token, not your account password.
set -euo pipefail
cd "$(dirname "$0")"
URL="${1:-}"
if [ -z "$URL" ]; then echo "Usage: ./push_to_github.sh https://github.com/<you>/<repository>.git"; exit 1; fi
case "$URL" in https://github.com/*/*.git|git@github.com:*/*.git) ;; *) echo "That does not look like a GitHub repository URL ending in .git"; exit 1;; esac
command -v git >/dev/null || { echo "git is not installed"; exit 1; }
if [ ! -d .git ]; then git init -q; fi
git config user.name  >/dev/null 2>&1 || git config user.name  "${GIT_AUTHOR_NAME:-FLOWMIND owner}"
git config user.email >/dev/null 2>&1 || git config user.email "${GIT_AUTHOR_EMAIL:-owner@example.invalid}"
# Safety: never push secrets or local data
if git ls-files --error-unmatch .env >/dev/null 2>&1; then echo "Refusing: .env is tracked. Remove it from git first."; exit 1; fi
if git grep -nE "(hf_[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,})" -- . ':!push_to_github.*' >/dev/null 2>&1; then echo "Refusing: something that looks like an API key is in a tracked file."; exit 1; fi
git add -A
git diff --cached --quiet || git commit -q -m "Prepare for GitHub upload"
git branch -M main
if git remote get-url origin >/dev/null 2>&1; then git remote set-url origin "$URL"; else git remote add origin "$URL"; fi
echo "Pushing $(git rev-list --count HEAD) commits to $URL ..."
git push -u origin main
echo "Done. Check that the repository is private: ${URL%.git}/settings"
