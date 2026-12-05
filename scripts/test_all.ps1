if ($env:DATABASE_URL) { throw "Unset DATABASE_URL before local database tests." }
$ErrorActionPreference = 'Stop'
$oldDb = $env:DB_NAME
$oldApp = $env:APP_ENV
$oldBridge = $env:HOLLO_BRIDGE_POSTGRES
$oldLegacy = $env:HOLLO_LEGACY_TEST_ROUTES
try {
    $env:DB_NAME = 'holloenterprise_test'
    $env:APP_ENV = 'testing'
    $env:HOLLO_BRIDGE_POSTGRES = '1'
    python -m scripts.setup_database
    if ($LASTEXITCODE -ne 0) { throw 'Test database setup failed' }
    Remove-Item Env:HOLLO_LEGACY_TEST_ROUTES -ErrorAction SilentlyContinue
    python -m pytest -v tests_staff
    if ($LASTEXITCODE -ne 0) { throw 'Staff-only tests failed' }
    $env:HOLLO_LEGACY_TEST_ROUTES = '1'
    python -m pytest -v tests tests_operations tests_integration
    if ($LASTEXITCODE -ne 0) { throw 'Regression tests failed' }
} finally {
    if ($null -eq $oldLegacy) { Remove-Item Env:HOLLO_LEGACY_TEST_ROUTES -ErrorAction SilentlyContinue } else { $env:HOLLO_LEGACY_TEST_ROUTES = $oldLegacy }
    if ($null -eq $oldBridge) { Remove-Item Env:HOLLO_BRIDGE_POSTGRES -ErrorAction SilentlyContinue } else { $env:HOLLO_BRIDGE_POSTGRES = $oldBridge }
    if ($null -eq $oldDb) { Remove-Item Env:DB_NAME -ErrorAction SilentlyContinue } else { $env:DB_NAME = $oldDb }
    if ($null -eq $oldApp) { Remove-Item Env:APP_ENV -ErrorAction SilentlyContinue } else { $env:APP_ENV = $oldApp }
}
