# Current release validation

See `REFINEMENT_RELEASE.md` for current tests: 18 targeted tests passed. The full PostgreSQL suite and cloud deployment have not been verified.

## Historical report (previous release)

# Release verification

20 new staff-workspace tests passed. 59 selected legacy/integration regression tests passed, with one PostgreSQL-dependent test skipped. Python syntax compilation and JavaScript syntax checks passed in the release environment.

The test environment used Linux FastAPI 0.128.2 and Starlette 0.50.0, not the exact pinned hosted versions. Database-dependent coverage used SQLite where supported; a full PostgreSQL server was not available. No actual communication was sent and no live deployment was performed. Run scripts/test_all.ps1 against the dedicated local PostgreSQL test database before committing the release.
