# Integration overview

One staff authentication system protects the combined FastAPI application. Customer contacts, requirements, inventory matching and historical records remain in their existing schemas. Staff-only intake and follow-up endpoints coordinate both schemas using the existing organization mapping. The original public portal is not mounted in normal runtime. Legacy routes are only available in an explicitly enabled local testing environment, never on Render or with a hosted database URL.

The new workflow stores staff drafts as communication records, checks contact permission at approval, and records genuine replies separately from simulated or manual handoffs. Existing employee assignment, appointments and lead approvals remain integrated. See UPGRADE_AND_RENDER.md for deployment steps.
