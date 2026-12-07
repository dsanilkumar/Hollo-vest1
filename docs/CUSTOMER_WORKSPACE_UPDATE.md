# Customer workspace update

Copy this release into your existing Git-connected Hollovest folder, preserving `.env`, `.git`, and `.venv`. Do not drop or recreate the PostgreSQL database. The ZIP contains source code, not the running database. Back up the current local database before migration, and use `python -m scripts.setup_database` with the existing local development configuration after running `scripts/test_all.ps1` against the separate test database.

The customer migration adds three nullable fields (city, address, notes) and does not delete rows. Existing records can be edited individually. Deletion is limited to unused customer records without login, requests, consent, communications, projects, visits or lead history. Contact destination changes revoke affected communication permissions. 

Create contacts and optional first requirements in Customers. Existing customers have an Add new requirement action; Customer requests is now primarily the analysis and appointment workspace. 

The CSV template accepts optional city, address, notes, permitted_channels (semicolon-separated whatsapp;email;phone), permission_evidence. Only record genuine authorization. Blank consent fields do not grant permission. Reimport never grants permission or changes profile details for existing customers; use the directory's permission action. No real message is sent at intake.

Verification performed: Python syntax, JavaScript syntax, modified templates, offline PostgreSQL migration DDL, static asset synchronization, five intake checks. Added integration tests for profile edit/delete, initial requirements, CSV permissions and reimport protection. Full PostgreSQL regression and browser tests still required.
