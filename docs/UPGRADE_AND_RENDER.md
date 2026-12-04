# Hollovest: upgrade, testing and Render demo

## 1. Existing Windows installation: preserve your records

The archive contains source code, not a PostgreSQL backup. The uploaded `.env` was empty. Your live database and original working configuration are on your computer, not inside the release. Both migration histories are unchanged. Keep the same `ORGANIZATION_ID`, DB name, DB credentials, and existing accounts. No new branches or employees are required if the original database is selected.

1. Stop Uvicorn and the automation worker with Ctrl+C. Back up your old source directory and the `holloenterprise_demo` database (pgAdmin > database > Backup > Custom, or the command below). Never place database backups or `.env` in Git.
2. Extract `Hollovest_Updated.zip` into a separate directory. Open the extracted `Hollovest_Updated` folder in VS Code. Do not delete your working original folder.
3. Copy your original **working** `.env` to the new folder. For the previously used path, run from the new project root:

```powershell
Copy-Item "$env:USERPROFILE\OneDrive\Documents\HolloEnterprise\.env" .\.env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell activation is blocked, use `Set-ExecutionPolicy -Scope Process Bypass`, then activate. If the original `.env` is missing or empty, copy `.env.example` and enter your actual local PostgreSQL password, DB settings and optional Groq credentials privately. Do not paste them in chat.

4. Edit `.env` (do not replace its database credentials):

```env
APP_NAME="Hollovest"
APP_ENV=development
DB_NAME=holloenterprise_demo
COOKIE_SECURE=false
INTEGRATION_ENABLED=true
INVENTORY_MODE=company
AUTO_RETRY_ASSIGNMENTS=true
WHATSAPP_PROVIDER=simulation
WHATSAPP_WEBHOOK_ENABLED=false
VOICE_PROVIDER=simulation
FOLLOW_UP_ENABLED=true
```

Retain the original `ORGANIZATION_ID`. With no Groq key, use `AI_PROVIDER=local` and `VOICE_AI_PROVIDER=local`. With your own valid key, you may use `AI_PROVIDER=groq` and `VOICE_AI_PROVIDER=groq`. The latter selects bounded contextual responses for ambiguous messages, not unrestricted model-generated facts. Known intents work locally. Do not enable external providers.

5. Clear stale shell overrides (only the variables shown):

```powershell
'DATABASE_URL','DB_NAME','APP_ENV','DB_PASSWORD','HOLLO_DEMO_PASSWORD','IVORY_BROWSER_ORIGIN' | ForEach-Object { Remove-Item "Env:$_" -ErrorAction SilentlyContinue }
python -c "from app.core.config import settings; print(settings.app_name, settings.database_url.database)"
python -m scripts.setup_database
```

Expected app/database: `Hollovest holloenterprise_demo`. The setup upgrades to the existing heads and checks metadata consistency; it preserves existing records. If it reports a different database, missing migration or drift, stop and diagnose; do not stamp, drop or reset. An existing organization is reused. No new admin is needed.

6. Terminal 1 (activated virtual environment):

```powershell
python -m uvicorn app.main:app
```

Terminal 2 (same folder, activate the new virtual environment):

```powershell
.\.venv\Scripts\Activate.ps1
python -m app.automation.worker
```

Open http://127.0.0.1:8000/portal and hard-refresh. Check http://127.0.0.1:8000/ready. Sign in with existing credentials. Your existing administrator display name is stored in the database; edit it in account/user management if desired. Historical messages remain unchanged.

## 2. Test locally before deploying

Use pgAdmin to create a separate `holloenterprise_test` database if it does not exist. Stop both local server and worker first. Run from the new root with the new environment active:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/test_all.ps1
```

The script switches to the dedicated test database, initializes both schemas, runs pytest, then restores environment variables. Do not point test code at the demo database. The full PostgreSQL test suite was not executable in the build environment. Check `docs/TEST_REPORT.md` for the actual portable checks performed. Use `docs/PHASE_CHECKLIST.md` for manual browser tests. For a follow-up preview, stop the local worker temporarily, open Admin > Customer requests > Three-day follow-up preview, load active follow-ups, choose the test enquiry reference, advance its next day, and refresh the customer journey. Repeat days 1–4. Day 4 is evaluation only. Restart the worker afterward. Scheduled steps display queued and dispatches display simulated; no real contact occurs.

## 3. Render — one protected demo web service

This application serves HTML, CSS, JS and FastAPI from the same origin. Do not split frontend/backend across Vercel and Render for this demo. The supplied `render.yaml` defines a free web service and free PostgreSQL database. `scripts.render_start` applies both migrations, optionally initializes a fresh admin, supervises the automation worker and the Uvicorn server, and binds to Render's `$PORT`. It uses HTTPS secure cookies and the Render URL for staff browser-origin checks. This is a password-gated **development simulation**, not a production deployment.

### Fresh hosted demo (no imported data)

1. Push the contents of `Hollovest_Updated` (including `render.yaml`, `.gitignore`, `.env.example`, and migrations) to a GitHub repository. Ensure `.env`, `.venv`, database dumps and backups are not committed. Private repository recommended.
2. Render dashboard > New > Blueprint > connect the repository and confirm the free service/database plans. The generated `HOLLO_DEMO_PASSWORD` is the extra browser access password. Retrieve it in Render's Environment settings; use username `demo`. Never publish it.
3. If the hosted database is empty, add `DEMO_ADMIN_EMAIL` and `DEMO_ADMIN_PASSWORD` (unique password of at least 12 characters) in the web service's environment variables and redeploy. The optional bootstrap only creates an initial admin when no company admin exists. Remove the bootstrap variables once the account is created. No default login password is bundled.
4. Open the Render URL, pass the browser access gate, then sign in normally. If using Groq, set `AI_PROVIDER=groq`, `VOICE_AI_PROVIDER=groq`, `GROQ_API_KEY` and your supported `GROQ_MODEL` in Render environment settings.

### Keep a copy of your existing local demo data on Render

Your local database cannot be reached through Render's `localhost`. You need to copy it into a hosted PostgreSQL database, not recreate every branch manually. Only transfer synthetic/test data to the hosted demo; do not upload real customers' confidential data, live credentials or fingerprint information. Rotate demo account passwords and revoke old sessions if needed before sharing a hosted copy.

**Use the manual deployment route if importing an existing dump.** Create an empty Render PostgreSQL database first (PostgreSQL 16 or newer compatible major version). Do not start the web service or run schema setup until the restore is complete. Use the official PostgreSQL 16 tools on Windows. For example, stop the worker and server, then:

```powershell
$pg = 'C:\Program Files\PostgreSQL\16\bin'
& "$pg\pg_dump.exe" -h localhost -p 5432 -U postgres -d holloenterprise_demo -Fc -f "$env:USERPROFILE\Documents\hollovest-demo.backup"
```

Enter your database password at the prompt. Keep the dump private. Adjust the user/port/path if yours differs. Review the backup before proceeding. On the Render PostgreSQL database's Networking settings, temporarily allow only your current public IP if needed. Copy the External Database URL privately. Restore into the **empty hosted target**, never your local database and never a running existing hosted database:

```powershell
$renderDb = Read-Host 'Paste Render External Database URL (keep private)'
& "$pg\pg_restore.exe" --no-owner --no-privileges --exit-on-error --single-transaction --dbname="$renderDb" "$env:USERPROFILE\Documents\hollovest-demo.backup"
if ($LASTEXITCODE -ne 0) { throw 'Restore failed; do not deploy until resolved.' }
Remove-Variable renderDb
```

If the URI requires SSL, use Render's SSL connection guidance. Use a `pg_restore` version compatible with your dump. Once restored, remove temporary external database access. Create a Render Web Service linked to GitHub with:

| Field | Value |
|---|---|
| Runtime | Python |
| Build command | `pip install -r requirements.txt` |
| Start command | `python -m scripts.render_start` |
| Health check path | `/ready` |
| Plan | Free for temporary demonstration |
| PYTHON_VERSION | `3.12.10` |
| DATABASE_URL | Render **Internal** Database URL |
| HOLLO_DEMO_PASSWORD | Unique strong 20+ character secret |
| APP_NAME | `Hollovest` |
| ORGANIZATION_ID | Same UUID as local database |
| AI_PROVIDER / VOICE_AI_PROVIDER | `local` or `groq` with own key |
| INVENTORY_MODE | `company` |
| FOLLOW_UP_ENABLED | `true` |

The launcher sets the safe simulation flags, origin and secure cookies. Do not set bootstrap admin variables if the database contains the existing admin. After deploy, compare company, employee, inventory and enquiry counts with local records. Local and hosted data are independent copies; updates do not automatically synchronize. Do not commit the database dump or URL to Git.

### Render limitations

Free web services sleep after inactivity; the background worker sleeps with the web process. Scheduled contacts are not guaranteed to run at the intended time on a free instance. Free Render PostgreSQL expires after 30 days; maintain your private backup and export before expiration. A reliable continuous worker and persistent production database need an appropriate paid/always-on service and production review. Physical biometric vendor integration, real phone/WhatsApp/email delivery, production tenant provisioning and external notification delivery are not enabled by this archive.

Official references: https://render.com/docs/deploy-fastapi ; https://render.com/docs/free ; https://render.com/docs/blueprint-spec ; https://render.com/docs/postgresql
