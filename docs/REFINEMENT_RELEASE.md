# Hollovest refinement release — 7 December 2026

Source: user-supplied `Hollovest .zip`, staff-only revision. This is an additive improvement, not a new service or database.

## Changes
- Requirement extraction: service-specific prompts and clarification questions, additional local service vocabulary, conservative checks against explicit city and numeric evidence. Invalid/conflicting Groq extraction falls back to the local parser. This is not a guarantee of AI accuracy, particularly with ambiguous or multilingual input. Historical extracted values are retained; current clarification questions are recomputed when opening a saved analysis.
- Recommendations: distinguish verified service packages from property listings and final quotes; include recorded timeline/bedroom information. No invented inventory. Current inventory matching rules and history retained.
- Follow-up: use stored budget, area and timeline alongside service and city. Do not send name, phone, email or raw notes in draft generation. Reject novel numeric claims from the model and fall back to a local draft. Staff approval, channel permission and delivery-mode checks are unchanged. Old drafts are retained; cancel and regenerate any outdated draft. Queue filter defaults to pending approval; use All activity to see other outcomes.
- Customer directory: request counts and direct customer-specific request history. Request register: service and lifecycle-stage filtering plus clarification questions. Existing lead approval logic retained.
- Dashboard: live organization-specific customer, request-stage, active project, overdue task, pending appointment, pending follow-up and pending lead-approval counts. Counts reflect actual stored records, not invented metrics.
- Appointments: review filter, chronological display of loaded records, branch-specific employee choices, existing server-side scheduling conflict checks retained. Existing appointment inbox loads up to 200 records.
- Projects: administrator-only module for creating linked/unlinked projects, recording scope and deadlines, changing project status, adding and updating tasks, assigning active employees, tracking task progress, blocked and overdue tasks. Completion requires every task done; progress is unweighted average of task progress. Audit records are created for mutations. Current portfolio loads latest 200 projects; customer selector loads first 100 contacts. Employee self-service, Gantt charts, billing and dependency tracking are not included.
- Navigation groups related customer and project tools. Styles and scripts synchronized between Render and Vercel. Existing single staff login and trusted origins retained.
- New operations migration `d120dec07001` adds `projects` and `project_tasks`; no existing table is dropped or reset by this migration. Existing setup/startup script is retained. Readiness requires the new tables.

## Validation performed in release environment
- `tests_staff/test_refinement_units.py`: 18 passed (local extraction, mocked AI, follow-up context, numerical claim guard, service recommendation and PostgreSQL migration SQL generation).
- Python compilation and JavaScript syntax checks: passed.
- Staff Jinja template parsing and asset equality checks: passed.
- Added end-to-end project lifecycle/permission/summary test to `tests_staff/test_staff_workspace.py`. This and the existing full suites were NOT executed in this environment: psycopg and pwdlib were unavailable and dependency installation was blocked. No live Groq request, PostgreSQL migration execution, browser UI or cloud deployment has been verified. Run the existing full test script on your machine before publishing.

## Local upgrade (Windows)
Keep `C:\Users\ADMIN\Downloads\Hollovest` as the only Git working folder. Stop the server/worker. Back up the source and local/hosted PostgreSQL databases privately. Extract `Hollovest_Refined_Release.zip` to a separate `Downloads\Hollovest_Refined_Release` folder (contains `Hollovest`). Copy the release onto your main folder, preserving `.git`, `.env` and `.venv`. Never use `/MIR` or delete the original database.

```powershell
$source = "$env:USERPROFILE\Downloads\Hollovest_Refined_Release\Hollovest"
$target = "$env:USERPROFILE\Downloads\Hollovest"
if (!(Test-Path "$source\operations_migrations\versions\d120dec07001_projects.py") -or !(Test-Path "$target\.git")) { throw 'Check folder paths' }
robocopy $source $target /E /XD .git .venv __pycache__ .pytest_cache /XF .env
if ($LASTEXITCODE -ge 8) { throw 'Copy failed' }
Set-Location $target
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```
Verify local `.env` uses local PostgreSQL and not hosted `DATABASE_URL`. Run `powershell -ExecutionPolicy Bypass -File scripts/test_all.ps1` and stop if failures. Then `python -m scripts.setup_database` and `python -m uvicorn app.main:app --reload`. In a second terminal, run `python -m app.automation.worker` for background AI analysis. Use existing credentials. Test projects with sample customer and employee; use simulation for communications.

## Deployment
After local tests and a private database backup, review `git status --short` and stage only source, migrations, mirrored assets, test files and documentation. Use `git --no-pager diff --cached --name-only` to review the list. Never commit `.env`, private CSVs, backups or credentials. Push to the same `main` branch. Render automatically runs database setup and migrations through `scripts.render_start`. Keep `/ready` and existing `DATABASE_URL`, Groq credentials, organization and HTTPS origin values unchanged. Keep Vercel root `vercel_frontend`, existing rewrites and static output. Verify the same commit is Ready on Vercel and Live on Render, then sign in and test the full workflow. Do not run parallel manual deploys.

Real WhatsApp and phone delivery remain manual handoffs; optional email submission requires configured Resend credentials and approval. Use only consented contacts and do not send live test messages. This release is not certified production-ready.
