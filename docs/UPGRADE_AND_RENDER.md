> Current refinement: see `REFINEMENT_RELEASE.md` for the new project migration and test results.

# Upgrade the existing Hollovest deployment

Use the current GitHub repository and the current Render web service/database and Vercel project. Do not create new services or delete the PostgreSQL database.

## 1. Protect your current installation

Back up the existing project (including uncommitted changes) and take a fresh PostgreSQL backup using your authorized database connection. Keep the backup private, outside Git. Do not expose the database URL or passwords. Close the local server and worker before upgrading. Keep your existing `.env`, `.venv`, `.git` and administrator credentials.

Extract `Hollovest_Refined_Release.zip` into a **new** folder named `Hollovest_Refined_Release` under Downloads, so it contains a `Hollovest` subfolder. In PowerShell:

```powershell
$source = "$env:USERPROFILE\Downloads\Hollovest_Refined_Release\Hollovest"
$target = "$env:USERPROFILE\Downloads\Hollovest"
if (!(Test-Path "$source\app\main.py") -or !(Test-Path "$target\.git")) { throw 'Check the extracted release and existing Git project paths.' }
robocopy $source $target /E /XD .git .venv __pycache__ .pytest_cache /XF .env
if ($LASTEXITCODE -ge 8) { throw 'Copy failed; do not deploy.' }
$oldAssets = Join-Path $target 'vercel_frontend\customer-static'
if (Test-Path $oldAssets) { Remove-Item $oldAssets -Recurse -Force }
Set-Location $target
```

This overlays the release without deleting the existing repository, environment or database. The one removed directory contains the retired public customer website's copied Vercel assets. Do not run `robocopy /MIR` on the whole project.

## 2. Test locally before publishing

Activate the existing virtual environment. Keep the existing local development database credentials. Never run test fixtures against the hosted database. Review `.env` privately: if DATABASE_URL points to a hosted database, remove that setting from the local test configuration first (retain a private backup).

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
powershell -ExecutionPolicy Bypass -File scripts/test_all.ps1
```

The script uses `holloenterprise_test` and enables retired routes only for the legacy test suite. Stop if tests fail. For local application use, ensure `APP_ENV=development` and `HOLLO_LEGACY_TEST_ROUTES` is absent. Use your existing local database settings.

```powershell
python -m scripts.setup_database
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/login and sign in with the existing local staff account. If the local database genuinely has no admin, use `python -m scripts.create_staff --help` for the supported creation arguments. Test Customers, CSV import with the sample, Customer requests, Appointment requests, AI Follow-up with a simulated or manual draft, and logout. Never send sample communications to real recipients.

## 3. Push one reviewed commit

```powershell
git status --short
git add -A -- app operations_app scripts operations_scripts migrations operations_migrations tests tests_operations tests_integration tests_staff vercel_frontend samples docs render.yaml .env.example .gitignore requirements.txt
git diff --cached --name-only
```

Review the staged list. No `.env`, password, API key, database export or personal customer CSV should be committed. Unstage unrelated changes before committing.

```powershell
git commit -m "Consolidate Hollovest into staff workspace"
git push origin main
```

## 4. Keep the current hosting services

Render: `https://hollovest.onrender.com`. Keep the existing PostgreSQL connection and organization ID. Build command `pip install -r requirements.txt`; start command `python -m scripts.render_start`; readiness path `/ready`. Preserve `DATABASE_URL`, existing Groq configuration, `HOLLO_PUBLIC_ORIGIN=https://hollovest-vercelfrontend.vercel.app`, and the Render service's HTTPS `RENDER_EXTERNAL_URL`. The existing active administrator is reused; bootstrap credentials are needed only for a fresh database with no administrator.

The new launcher disables legacy automated outbound follow-up jobs and uses staff approval. It retains background analysis and recommendation work. It runs the existing schema migrations without resetting records and retires outstanding legacy automatic plans/communications while retaining their history.

Do not change the existing service to a new Blueprint or provision a new database using render.yaml. Wait for the automatic deployment to be Live, and do not trigger duplicate manual deploys. Only after the new release is live, remove `HOLLO_DEMO_PASSWORD` and unused old bootstrap credentials from Render if present. This may trigger another deployment; the new code does not require that password.

Vercel: `https://hollovest-vercelfrontend.vercel.app`. Keep the existing project, production branch main, Root Directory `vercel_frontend`, Framework Other, Output Directory `.`. No database or AI secrets belong on Vercel. Staff static assets are included locally and the remaining routes proxy to Render. Both hosting services should deploy the same commit. No separate public customer portal is needed.

## 5. Verify after deployment

- https://hollovest.onrender.com/ready returns a successful readiness response.
- https://hollovest-vercelfrontend.vercel.app/ opens the single staff login.
- Existing administrator signs in; no separate demo-password screen.
- Customers, Customer requests, appointments and AI Follow-up work, including CSS/JS and mobile layout.
- Existing employee, inventory and business records remain available.
- Old customer portal redirects to staff login; unauthenticated users cannot read private customer records.
- Staff can review a draft without actually sending it, and must verify contact permission before approval.

## Optional provider setup

Manual handoffs and simulation do not require provider keys. Optional live email uses `RESEND_API_KEY` and `FOLLOWUP_FROM_EMAIL` on Render, with an authorized verified sender and company approval. Do not enable real communication until consent, privacy, staff access and delivery behavior are tested. WhatsApp and phone are manual handoffs, not automated live delivery in this release. Render free-tier sleep can delay responses.

The full PostgreSQL suite and the live deployment have not been verified in the release build environment. If a deployment fails, inspect its logs before making any further changes. A database migration or retirement of old automation state is not undone by a Git rollback alone; retain the backup.
