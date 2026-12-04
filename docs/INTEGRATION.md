# Integration architecture and test workflow

## Schema boundaries

`app/` is the customer application, `operations_app/` the operations application. Each retains its own SQLAlchemy metadata and historical migrations. Customer tables use `public`, operations tables use the PostgreSQL search_path `operations`. The unified ASGI entry point is `app.main:app`; `operations_app.main` exists to preserve the standalone operations regression tests, not as the normal deployment entry point.

`app/integration/inventory.py` maps verified Operations records to the customer inventory contract without exposing the operations database to customer browsers. The default `INVENTORY_MODE=company` does not substitute invented data for missing records. A separate legacy demo mode (`INVENTORY_MODE=demo`) is available for synthetic local development only. Service packages are not a guaranteed final price or scope.

`app/integration/bridge.py` uses explicit schema-qualified SQLAlchemy Core table references and the staff ORM. A lead handoff is keyed by the persistent customer review UUID, with a unique constraint in Operations. Staff approval and the customer review update are in the same database transaction. The existing staff role and branch checks remain authoritative. Customer withdrawal is checked before approval; pending withdrawn reviews are synchronized by the worker. No external customer contact is triggered by the staff approval itself. Customer request decisions create an Operations appointment in the same transaction and check employee skill and overlap; cancellation updates the linked record. The reception integration verifies organization, branch, customer and enquiry scope; an already-open linked visit is reused. The customer journey read returns only the customer's own scoped operations records.

Both historical migration histories are retained. Operations revision `c120dec04016` adds explicit transaction/price-basis/bedroom metadata, customer review ID, enquiry link for visits and customer appointment request link. `scripts.setup_database` upgrades both schemas and creates a shared organization with the configured organization UUID. The user and session tables are intentionally not flattened. No old production/development database is automatically merged.

## Three-day follow-up demo without waiting

The supplied Phase 15 `scripts.preview_follow_up` utility supports advancing the development workflow using a specified enquiry UUID and day. Check the exact command options:

```powershell
python -m scripts.preview_follow_up --help
```

Stop the continuous worker before using the preview command, and use only development test accounts. Obtain the full enquiry UUID from `public.follow_up_plans.enquiry_id` in pgAdmin. Run `python -m scripts.preview_follow_up --enquiry-id YOUR_UUID --day 1 --confirm-simulation`, then repeat for days 2, 3 and 4 in order. The script processes the matching simulated dispatches itself. Day 4 evaluates the outcome; it is not an additional contact. Do not change system time, and do not run these operations against live customers. The application does not schedule real calls. It records consent and stops subsequent simulated contact when the customer opts out or expresses lack of interest.

## Normalized biometric device events (Developer B)

1. Create an active branch, staff login and employee profile.
2. In Biometric devices, register a device, copy its generated device ID and one-time credential securely, and map the external employee identifier. Only the credential hash is stored.
3. Vendor middleware can submit a normalized event to `POST /api/v1/business/devices/{device_id}/events` with `X-Device-Token` header. Body format: `{"external_id":"employee-device-id","event_id":"vendor-stable-event-id","direction":"in","occurred_at":"2026-12-04T09:00:00+05:30"}`. Use actual current event time and stable vendor IDs; the receiver rejects old/future, unmapped and unauthorized events and deduplicates exact replays.
4. `python -m operations_scripts.device_bridge --help` documents the CSV adapter. The supplied `samples/device_events.csv` is fictional and has historical example timestamps; update to current test timestamps before trying it. No thumbprint template or image is needed or stored by the normalized receiver.
5. Real machine compatibility requires vendor/model/SDK/protocol, device authorization and legal/privacy review. Customer identification by fingerprint is not implemented. The authorized staff Customer requests page links existing customer enquiries to in-person reception check-in.

## Real deployment work not included

Live Meta sending and telephony are disabled; approved templates, verified recipients, telephony vendor, call consent/disclosure, external delivery idempotency and webhook reconciliation must be designed/tested first. The business analytics and notifications report local persisted events, not guaranteed external delivery or actual revenue. Review cross-schema access privileges, migration rollback strategy, concurrent approval/booking, branch routing and customer identity handling before a production release.
