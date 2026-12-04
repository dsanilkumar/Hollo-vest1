# Hollovest updated release — verification report

## Current build results

- Full regression suite collection: **457 tests** (customer, operations, integration and new regression checks).
- Selected portable regression run: **157 passed, 1 skipped**. This included unit tests, page/API shell checks, isolated SQLite operations workflows and SQLite attached-schema integration workflows. One PostgreSQL-specific reset test was skipped. The remaining 299 collected cases were not executed in this final selected run.
- The new integration scenarios passed: actual three-day simulated workflow with both channels and Day 4 completion, six simulated dispatches and no false interest, active voice session reuse, automatic retry after employee returns, revoked-consent guard, voice lookup against fresh inventory including reservation changes, and listed-location retrieval.
- Both original Alembic migration histories compiled to PostgreSQL SQL offline; all 18 original migration source files were byte-identical to the upload. No new migration or schema redesign was introduced.
- Python compilation and JavaScript syntax checks passed. Render YAML parsed successfully. Hosted database URL configuration and demo access gate were exercised in automated tests.

## Limits and next acceptance step

The execution environment did not provide a running PostgreSQL server. A broader initial selected run attempted one PostgreSQL-dependent test and received a connection-refused error; the final portable selection excluded that test. This was an environment blocker, not a passed test. PostgreSQL-specific migrations, full tests, reset behavior, real row-lock concurrency, the user's existing database, browser microphone/audio playback, live Groq calls and an actual Render deployment were not verified here. The uploaded Windows virtual environment was not shipped; the portable run used the pure Python psycopg/pwdlib packages from the upload with the sandbox's available dependencies and libpq.

Do not interpret the 157 portable passes as a full PostgreSQL certification. Run `powershell -ExecutionPolicy Bypass -File scripts/test_all.ps1` against the dedicated `holloenterprise_test` database on your computer, then follow `docs/PHASE_CHECKLIST.md`. Stop the demo server/worker during full local regression testing. Do not use the development or real client database as the test database.

The application remains a protected development simulation. No external calls, WhatsApp or email sending, physical fingerprint recognition or production certification are provided. Full open-ended multilingual conversation and conversational appointment booking are not implemented. See the correction register for remaining refinements.
