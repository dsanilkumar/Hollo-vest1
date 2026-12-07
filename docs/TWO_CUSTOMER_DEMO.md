# Hollovest two-customer demo update

## Update the existing installation

Preserve the original `.git`, `.env`, `.venv` and PostgreSQL database. Stop Uvicorn and the automation worker. Copy the updated release over the Git-connected `Hollovest` folder. Do not reset or drop PostgreSQL. Run `powershell -ExecutionPolicy Bypass -File scripts/test_all.ps1` against the local test database, then `python -m scripts.setup_database` against local development.

## Prepare the demonstration data

Run `python -m scripts.prepare_two_customer_demo` for a read-only preview. Verify the removal list. If every listed customer is disposable local test data, run `python -m scripts.prepare_two_customer_demo --apply` and type `KEEP TWO` only when ready. The script uses the configured local database credentials to create a timestamped PostgreSQL backup in Downloads, then removes the other local contacts and their linked customer workflow records in one transaction. It refuses hosted databases, linked login accounts and linked projects. Existing organization, branches, departments, employees, inventory, projects, audit records and unrelated data are preserved. Keep the backup private. `samples/customers.csv` contains Aarav Mehta and Dev Shah, using fictional reserved phone numbers and example.com addresses. The script adds either contact if missing; do not import the old 12-customer CSV again. It does not grant real channel permission or reverify inventory.

## Demo workflow

Start the web server and worker. Open Customer Requests, select Aarav, and click Refresh AI analysis. Check current verified inventory and the current recommendation. RE01 can match if it is available, verified and has the specified price and area. A generic plot is treated as residential or commercial only when its verified inventory title explicitly says so.

Open AI Follow-up. Generate a draft for Aarav, choose Simulation, approve it, and select **I'm interested — demo**. The same demo action is available on Customer Requests. This creates a visibly simulated lead and does not send a message or record a genuine customer reply. Open Lead Approvals, select the lead, and approve it. Assignment requires a present, available employee with the matching service skill and remaining capacity. Mark the relevant employee present in Attendance if needed. Test Dev's construction requirement similarly.

The demo action is restricted to the two designated fictional contacts and a local development/testing database. It is not available on hosted Render. Real lead qualification still requires a genuine recorded response and real outbound communication requires verified permission. Fictional CSV contacts cannot be used for actual outbound communication.

Organization selectors are automatically hidden when there is exactly one available organization. The internal organization ID and authorization boundaries are retained. Multiple organizations remain supported for authorized super administrators.

No new migration is needed for this update. Existing `e120dec07002` and `d120dec07001` migrations remain required. Full PostgreSQL integration and browser testing must be completed locally before deployment.
