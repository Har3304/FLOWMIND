@echo off
REM Push this repository to a new, empty, private GitHub repository.
REM Usage: push_to_github.bat https://github.com/<you>/<repository>.git
REM When GitHub asks for a password, give a personal access token, not your account password.
setlocal
cd /d "%~dp0"
if "%~1"=="" (
  echo Usage: push_to_github.bat https://github.com/^<you^>/^<repository^>.git
  exit /b 1
)
where git >nul 2>nul || (echo git is not installed. Get it from https://git-scm.com & exit /b 1)
if not exist .git git init -q
git config user.name >nul 2>nul || git config user.name "FLOWMIND owner"
git config user.email >nul 2>nul || git config user.email "owner@example.invalid"
git ls-files --error-unmatch .env >nul 2>nul && (echo Refusing: .env is tracked. Remove it from git first. & exit /b 1)
git add -A
git diff --cached --quiet || git commit -q -m "Prepare for GitHub upload"
git branch -M main
git remote get-url origin >nul 2>nul && (git remote set-url origin %1) || (git remote add origin %1)
echo Pushing to %1 ...
git push -u origin main || exit /b 1
echo Done. Check in the repository settings on github.com that it is private.
endlocal
