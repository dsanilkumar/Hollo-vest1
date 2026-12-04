# Hollovest acceptance checklist

Use synthetic test records and the original demo organization. Do not reset existing data just to test. Run the dedicated PostgreSQL test suite before declaring acceptance. A checkbox below is a user acceptance task, not an assertion that it has been performed.

| Phase | Manual acceptance check | Expected result |
|---|---|---|
| 1 Company | Sign in, open Company, verify existing branches/departments | Existing organization, branches and departments retained |
| 2 Staff | Open Employees, check roles/skills, record IN/OUT for a test employee | Attendance changes presence; eligible employees only |
| 3 Inventory | Open Inventory, verify a demo listing, test unavailable/stale record | Only eligible verified inventory is returned |
| 4 Customer | Submit new property enquiry with explicit permissions; wait for worker | Analysis, matches, recommendation and schedule visible |
| 5 Voice | Start/resume, ask saved requirement, ask current matches, change city/budget, ask discount, try microphone/playback | Grounded text, no silent edit/discount, no duplicate active session; browser audio depends on browser support |
| 6 Follow-up | Separate new unresponsive enquiry; stop local worker; Admin Customer requests > Three-day follow-up preview; advance days 1–4 | Six simulated dispatches with both channels, cycle completes, no false interest. Separate cases: explicit interest, negative, opt-out stop subsequent contact. Restart worker |
| 7 Appointments | Request future visit, confirm qualified employee in admin, attempt overlapping slot, cancel | Both portals agree; overlap rejected; request not booked until confirmed |
| 8 Reception/biometric | Find customer by exact email, verify identity, select enquiry/branch, check in twice; test normalized employee device event replay | One active visit; eligible assignment and notification; duplicate event handled; no physical fingerprint recognition |
| 9 Analytics | Open analytics after test activity, compare counters/charts and export CSV | Counts reflect recorded local activity; no revenue claims |
| 10 Security/reset | Use separate disposable demo copy for destructive reset test; verify roles, scope, sign-out and forbidden cross-account access | No unrelated records removed; local reset requires explicit confirmation; hosted reset disabled |
| 11 Automated tests | Run scripts/test_all.ps1 against holloenterprise_test | All PostgreSQL-backed tests pass on the user's machine before release acceptance |
| 12 Render | Restore test-only DB copy before deployment or use fresh hosted DB; deploy, sign in, verify readiness, repeat smoke tests | Protected HTTPS demo working with both processes while awake |

## Correction register

| ID | Status in this update |
|---|---|
| C01–C03 | Contextual grounded voice responses, fresh inventory and recent conversation context implemented; Groq selects safe bounded responses for ambiguous text, not unrestricted generative conversation |
| C04–C05 | Revised location/budget recognized in common phrases; no automatic mutation. Use a fresh enquiry or staff review for changes |
| C06 | Active-session reuse and consolidation of duplicates on next start or scheduled contact |
| C07 | Clear pending-assignment guidance; detailed per-employee reason diagnostics not added |
| C08 | Automatic retry of still-consented approved simulated leads under prior authorized approval; opt-out/negative checks; manual retry remains |
| C09 | Visible current matches refresh periodically while idle; saved recommendation snapshots stay historical by design |
| C10 | Known typo aliases and some additional Hindi/Telugu consent/negative/contact phrases; broad arbitrary typo or language understanding not guaranteed |
| C11 | Start/resume combined; speech and session controls remain available |
| C12 | Existing live status refresh retained with clearer pending specialist; browser integration requires local acceptance |
| C13 | Optional city/locality suggestions from current verified inventory and known spelling normalization; free-text locations still accepted |
| C14 | Browser speech-language selection and limited multilingual intent patterns; full fluent translated assistant output not implemented |
| C15 | Product branding updated; stored historical content/admin name unchanged; simulation disclosures intentionally retained |
| C16 | Existing holloenterprise_demo database explicitly allowed |
| C17 | Voice directs customer to existing consultation request form; full conversational booking not implemented |
| C18–C19 | Admin follow-up simulation preview and corrected CLI documentation using full enquiry UUID |
