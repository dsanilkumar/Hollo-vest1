# Hollovest

**Powered by HolloConnect AI**

Integrated Developer A (customer intelligence, through Phase 15) and Developer B (business operations, through its Phase 12). This is a development/demo source release, not a production-certified or live telephony release. The client organization defaults to Ivory Construction; the software product is Hollovest.

## Start here — existing Hollovest installation

**Do not create a replacement database or reset customer activity.** Read [Upgrade and Render](docs/UPGRADE_AND_RENDER.md) first. It explains the existing `holloenterprise_demo` upgrade, backup, local tests and hosted demo options. The fresh-install instructions below apply only if you do not already have a database. See [current verification](docs/TEST_REPORT.md) and [phase checklist](docs/PHASE_CHECKLIST.md).

## What is integrated

- One FastAPI server, one PostgreSQL database, separate customer (`public`) and staff (`operations`) schemas. The original user/session tables and both migration histories are deliberately preserved, with separate authenticated customer and staff accounts/cookies.
- Operations inventory feeds the customer recommendation engine. Only same-organization, active, available, recently verified records with explicit price basis and complete matching fields are used. Real-estate purchase and monthly rent are distinguished. Complete service packages for interiors, construction, renovation, architecture and consultation can also be matched. No invented inventory fallback in company mode.
- Positive simulated WhatsApp/voice customer responses create a persistent review. The worker transfers it into Operations Lead Approvals with a stable event ID. Staff decisions, assignments and customer-visible statuses are connected. Withdrawal blocks a pending approval. Staff approval attempts the existing skill/presence/capacity assignment algorithm and records an in-app notification.
- Customer appointment requests are visible in the staff Customer requests workspace. Staff confirmation creates a real local booking in Operations and checks for employee schedule overlap; cancellation is synchronized in either direction. The request is not booked until staff confirms it.
- Authorized reception staff can find a returning customer by exact registered email, select the saved enquiry and confirm the arrival. The operations assignment engine selects eligible present employees; customer and staff can view the resulting visit/assignment. Staff must verify the customer's identity in person.
- Employee profiles, attendance, normalized biometric device events, in-app notifications, company/branch/department, security, analytics and inventory import are retained.
- Hollovest branding and “Powered by HolloConnect AI” footers appear on both portals.

## Windows setup — fresh integrated database

1. Stop any old Uvicorn/automation processes. Keep both original project folders and databases as backups. **Do not overwrite your old project.** The archives contain source code, not a merged PostgreSQL data export; existing accounts and business records are not automatically imported.
2. Extract `Hollovest_Updated.zip` to a new folder and open its `Hollovest_Updated` directory in VS Code.
3. In PowerShell, from that directory:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

4. In pgAdmin 4, connect to your PostgreSQL server. Right-click Databases > Create > Database. Create `holloenterprise` and `holloenterprise_test` separately, owned by your database login (default `postgres`). Alternatively execute the following SQL commands **one at a time** in Query Tool on the existing `postgres` database, with auto-commit enabled:

```sql
CREATE DATABASE holloenterprise;
```

```sql
CREATE DATABASE holloenterprise_test;
```

5. Edit the newly created `.env`. Replace `DB_PASSWORD="change_me"` with your actual PostgreSQL installation password. If necessary change DB_USER/HOST/PORT. Keep `DB_NAME=holloenterprise`, `APP_ENV=development`, `APP_NAME="Hollovest"`, `INTEGRATION_ENABLED=true`, `INVENTORY_MODE=company`. Do not change ORGANIZATION_ID after initializing your company. Use local AI first; optionally set `AI_PROVIDER=groq`, `GROQ_API_KEY` and a supported Groq model from your own account. Keep real communication disabled (WHATSAPP_PROVIDER=simulation, WHATSAPP_WEBHOOK_ENABLED=false, VOICE_PROVIDER=simulation). No paid communication subscription is required for the demo.

6. Clear any stale PowerShell overrides from your previous project, then initialize both schemas and the shared organization:

```powershell
Remove-Item Env:DB_NAME -ErrorAction SilentlyContinue
Remove-Item Env:APP_ENV -ErrorAction SilentlyContinue
Remove-Item Env:DB_PASSWORD -ErrorAction SilentlyContinue
python -m scripts.setup_database
```

The setup script verifies the target database, runs both Alembic histories, checks migration consistency and creates the default organization with the exact configured customer organization UUID. It does not create a default password or import old customer records. Re-running it against the same new database is supported. Do not generate new migrations or stamp existing databases to bypass history. To inspect revisions manually:

```powershell
python -m alembic current
python -m alembic -c operations_alembic.ini current
```

Expected heads: customer `46bd87a15015`, operations `c120dec04016`. The operations history's version table lives in `operations`, not `public`.

7. Create a staff company administrator. Choose your own password when prompted (minimum 12 characters); it is not printed. Do not create the account twice if it already exists.

```powershell
python -m operations_scripts.create_admin --name "Hollovest Administrator" --email "admin@example.com" --role company_admin
```

Staff login email: `admin@example.com`; password: the one you enter at the prompt. Customers register independently on the customer website. Neither account gives permissions in the other portal.

8. Start both processes, each in its own VS Code terminal in the project root. Activate `.venv` in both terminals.

```powershell
# Terminal 1
python -m uvicorn app.main:app
```

```powershell
# Terminal 2
.\.venv\Scripts\Activate.ps1
python -m app.automation.worker
```

Open http://127.0.0.1:8000/portal (the browser root also redirects there). Use the same port and hostname in both portals.

| Page | URL |
|---|---|
| Combined landing page | http://127.0.0.1:8000/portal |
| Customer website | http://127.0.0.1:8000/website/ |
| Customer login/register | http://127.0.0.1:8000/website/login or /website/register |
| Customer dashboard | http://127.0.0.1:8000/website/dashboard |
| Staff login | http://127.0.0.1:8000/login |
| Staff dashboard | http://127.0.0.1:8000/dashboard |
| Inventory | http://127.0.0.1:8000/dashboard/inventory |
| Lead approvals | http://127.0.0.1:8000/dashboard/approvals |
| Appointment requests and linked reception | http://127.0.0.1:8000/dashboard/customer-requests |
| Employee operations | http://127.0.0.1:8000/dashboard/employees |
| Health/readiness | http://127.0.0.1:8000/ready |
| Combined API docs | http://127.0.0.1:8000/docs |

The old customer-only `/website/staff` page redirects to the operations lead review page when integration is enabled. Use the B staff account, not an old A manager login. Customer and staff cookies are `hollo_customer_session` and `hollo_staff_session`. The public API auth remains `/api/v1/auth`; the staff API auth is now `/api/v1/staff-auth`, and staff browser login is `/api/v1/browser/login`. Existing `X-Ivory-Request` and `IVORY_BROWSER_ORIGIN` are legacy technical identifiers, not visible branding.

## First end-to-end demo

1. Staff login: Company > create an active Bengaluru branch and Real Estate department. Create an employee user under User Management, then create the matching employee profile under Employees with real_estate skill, available/active and positive capacity. Record today's attendance as `in` for that employee.
2. Inventory: add an actual verified property or a clearly labelled **test-only** record in this development database. For an isolated demo example use `DEMO-001`, title `[DEMO ONLY] Test residential plot`, city Bengaluru, locality Indiranagar, type residential plot, transaction purchase, price basis total, price 10000000, area 1500, availability available, active, verified. Do not mark fictitious records verified in a real client database. Actual inventory rows need current verification (within 30 days), explicit transaction and price basis, nonzero total/monthly price and area, city and locality. If these fields are missing, matching excludes the record. Rental price basis must be monthly; purchase and service package basis must be total. Service package quotes and coverage still require staff confirmation.
3. Customer: register a fresh account, select real estate and submit: `I want to buy a 1500 sqft residential plot in Indiranagar Bengaluru within 1.2 crore. I want to proceed within two months.` Grant WhatsApp and telephone permissions for the simulation if desired. The worker analyzes, searches Operations inventory, creates a recommendation and schedules permitted follow-ups. Dashboard Refresh status and Journey refresh show the results. If no suitable verified inventory exists, the system reports no matches rather than making up properties.
4. Customer: simulate an incoming response `Yes, I am interested` or `Please call me`. The worker hands off the review to Operations. The route uses an exact branch name/code/city match; if multiple or no city matches exist, set `INTEGRATION_BRANCH_ID` to the intended active branch's UUID in `.env` and restart the worker. Ambiguous leads remain pending without arbitrary branch routing. A staff admin/team leader at that branch sees the lead in Lead Approvals. Click Approve and supply a decision note. Staff sees the assignment and in-app notification if an eligible employee is present; otherwise approval stays approved without an employee and can be retried from the operations screen.
5. Customer: refresh the Journey panel; it shows operations decision and assigned staff. For a separate lead, simulate `STOP` before approval and confirm the pending review becomes withdrawn and follow-ups stop. Simulated lead summaries are labelled as simulated; do not use them as actual customer interest.
6. Customer: request a future branch visit in Bengaluru. Staff: Customer requests > choose the correct branch and qualified employee, confirm. Customer refresh: status confirmed; Operations Appointments contains the booked slot. Submit an overlapping booking to verify rejection; cancel from either portal and verify both update.
7. Staff at reception: Customer requests > enter exact registered email after verifying identity in person > choose the recorded enquiry and arrival branch > Confirm arrival and match employee. Check Reception, AI Assignment and Notifications. Repeat check-in to verify the existing active visit is returned instead of duplicating it. Check out or complete the visit using the normal staff workflow.
8. Test the three-day workflow using the development preview command documented in `docs/INTEGRATION.md`. Use a separate enquiry for an unresponsive customer, one for interest and one for opt-out.

## Tests (dedicated test database only)

Stop both server and worker. Create `holloenterprise_test` as above. From the activated venv:

```powershell
$env:DB_NAME = "holloenterprise_test"
$env:APP_ENV = "testing"
$env:HOLLO_BRIDGE_POSTGRES = "1"
python -m scripts.setup_database
python -m pytest -v
Remove-Item Env:DB_NAME -ErrorAction SilentlyContinue
Remove-Item Env:APP_ENV -ErrorAction SilentlyContinue
Remove-Item Env:HOLLO_BRIDGE_POSTGRES -ErrorAction SilentlyContinue
```

Alternatively, run `powershell -ExecutionPolicy Bypass -File scripts/test_all.ps1` (temporarily sets and restores the variables). Do not run the database-dependent suites on the development/client database. The complete collected test suite includes the original and added regression cases. The compatibility test report is in `docs/TEST_REPORT.md`; real PostgreSQL execution and locking must still be verified on your machine. With `HOLLO_BRIDGE_POSTGRES=1`, integration tests use real PostgreSQL; otherwise the new integration tests run with isolated SQLite attached schemas for portable checking.

## Deployment / safety limitations

- This ZIP integrates the local workflow, but does not enable real WhatsApp sending, PSTN/mobile outbound AI calls, external push notifications, or physical customer fingerprint/biometric recognition. The browser voice, communications and three-day follow-ups are simulations. B's normalized employee-device event receiver and CSV bridge remain, with real vendor SDK/hardware verification pending.
- One configured organization is connected to the customer website in this release. Multiple staff organizations may exist, but their inventory/leads are isolated. Production tenant onboarding, security reviews, real provider setup/verification, phone ownership, data retention, rate limiting, backup/restore/load/concurrency and legal requirements need further work. Run locally until those are complete.
- No existing PostgreSQL records or live credentials are included. Preserve the original projects and databases; importing real customer/company data requires an explicit migration plan and matching identifiers. Do not import secrets into Git. Both the original uploaded `.env` files and virtual environments were excluded. Rotate any credential that has been shared outside your trusted team.
