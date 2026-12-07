import argparse
import csv
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, text

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.customer.models import Customer, Enquiry
from app.integration.demo import DEMO_CONTACTS, local_demo_enabled
from app.integration.reset import reset_records
from app.integration.staff_inputs import parse_contacts_csv
from app.integration.staff_workspace import add_request, upsert_contact
from operations_app.core.database import engine as operations_engine

ROOT = Path(__file__).resolve().parents[1]


def verify_environment():
    if not local_demo_enabled() or settings.app_env != 'development':
        raise SystemExit('This command is allowed only in a local development workspace.')
    if engine.url.database != 'holloenterprise_demo':
        raise SystemExit('Expected the local holloenterprise_demo database; nothing changed.')
    if operations_engine.url.host not in {'localhost', '127.0.0.1', '::1'}:
        raise SystemExit('Operations database is not local; nothing changed.')
    if (operations_engine.url.host, operations_engine.url.port, operations_engine.url.database) != (engine.url.host, engine.url.port, engine.url.database):
        raise SystemExit('Customer and operations database configurations differ; nothing changed.')
    if settings.whatsapp_provider == 'meta' or settings.whatsapp_webhook_enabled:
        raise SystemExit('Disable live communication providers before preparing demo data.')


def make_backup(pg_dump):
    executable = pg_dump or shutil.which('pg_dump')
    if not executable and os.name == 'nt':
        candidate = Path(r'C:\Program Files\PostgreSQL\17\bin\pg_dump.exe')
        if candidate.is_file():
            executable = str(candidate)
    if not executable:
        raise SystemExit('pg_dump not found. Pass --pg-dump with the installed executable path.')
    backup = Path.home() / 'Downloads' / f'Hollovest_Before_Two_Customers_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:6]}.backup'
    backup.parent.mkdir(parents=True, exist_ok=True)
    url = engine.url
    env = os.environ.copy()
    env['PGPASSWORD'] = url.password or ''
    subprocess.run([str(executable), '-h', url.host, '-p', str(url.port or 5432), '-U', url.username,
                    '-Fc', '-f', str(backup), url.database], env=env, check=True)
    if not backup.is_file() or backup.stat().st_size == 0:
        raise SystemExit('Database backup not created; no records changed.')
    print(f'Backup saved: {backup}')
    return backup


def run_sql(db, sql, params):
    return db.execute(text(sql), params)


def remove_contact(db, customer):
    params = {'org': settings.organization_id, 'customer': customer.id}
    if customer.user_id is not None:
        raise RuntimeError(f'{customer.full_name} has a linked login account. No changes committed.')
    if run_sql(db, 'SELECT id FROM operations.projects WHERE organization_id=:org AND customer_id=:customer LIMIT 1', params).first():
        raise RuntimeError(f'{customer.full_name} has a linked project. No changes committed.')
    if run_sql(db, "SELECT id FROM public.communication_dispatches WHERE customer_id=:customer AND status='processing' LIMIT 1", params).first():
        raise RuntimeError('Communication is processing. Stop the worker and retry later.')
    reset_records(db, settings.organization_id, customer.id)
    run_sql(db, 'DELETE FROM operations.employee_assignments WHERE organization_id=:org AND (visit_id IN (SELECT id FROM operations.customer_visits WHERE organization_id=:org AND customer_id=:customer) OR approval_id IN (SELECT id FROM operations.lead_approvals WHERE organization_id=:org AND customer_id=:customer))', params)
    run_sql(db, 'DELETE FROM operations.lead_approvals WHERE organization_id=:org AND customer_id=:customer', params)
    run_sql(db, 'DELETE FROM operations.customer_visits WHERE organization_id=:org AND customer_id=:customer', params)
    run_sql(db, 'DELETE FROM public.consents WHERE customer_id=:customer', params)
    run_sql(db, 'DELETE FROM public.customers WHERE organization_id=:org AND id=:customer', params)


def main():
    parser = argparse.ArgumentParser(description='Preview or prepare exactly two fictional local demo customers.')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--pg-dump')
    args = parser.parse_args()
    verify_environment()
    rows = parse_contacts_csv((ROOT / 'samples' / 'customers.csv').read_bytes())
    if len(rows) != 2 or {row[0].phone: str(row[0].email) for row in rows} != DEMO_CONTACTS:
        raise SystemExit('Two-customer sample file does not match the designated demo contacts.')
    with SessionLocal() as db:
        records = list(db.scalars(select(Customer).where(Customer.organization_id == settings.organization_id).order_by(Customer.full_name)))
        kept = [c for c in records if DEMO_CONTACTS.get(c.phone) == (c.email or '').lower() and c.phone in DEMO_CONTACTS]
        removed = [c for c in records if c not in kept]
        if any(c.phone in DEMO_CONTACTS for c in removed):
            raise SystemExit('An existing record uses a reserved demo phone with a different email. Review it manually; nothing changed.')
        print('KEEP:', ', '.join(c.full_name for c in kept) or 'none yet')
        print('REMOVE:', ', '.join(c.full_name for c in removed) or 'none')
        print('ADD IF MISSING:', ', '.join(data.full_name for data, _, _ in rows if not any(c.phone == data.phone for c in kept)) or 'none')
        print('Employee accounts, branches, departments, inventory, projects, audit logs and unrelated records are not reset.')
        if not args.apply:
            print('Preview only. Stop the web server and worker, review this list, then rerun with --apply.')
            return
        if input('Type KEEP TWO to confirm deletion of the listed local customers and their linked workflows: ').strip() != 'KEEP TWO':
            print('Cancelled. No data changed.')
            return
        make_backup(args.pg_dump)
        db.rollback()
        try:
            db.execute(text("SET LOCAL lock_timeout = '5s'"))
            db.execute(text('LOCK TABLE public.customers IN SHARE ROW EXCLUSIVE MODE'))
            current = list(db.scalars(select(Customer).where(Customer.organization_id == settings.organization_id).order_by(Customer.full_name).with_for_update()))
            expected = {c.id for c in records}
            if {c.id for c in current} != expected:
                raise RuntimeError('Customer list changed after preview. Run the command again.')
            for customer in current:
                if not (customer.phone in DEMO_CONTACTS and DEMO_CONTACTS[customer.phone] == (customer.email or '').lower()):
                    if customer.phone in DEMO_CONTACTS:
                        raise RuntimeError('Conflicting demo phone. Nothing changed.')
                    remove_contact(db, customer)
            for data, service, requirement in rows:
                customer, created = upsert_contact(db, settings.organization_id, data, 'company_csv')
                if not customer.is_active:
                    raise RuntimeError(f'{customer.full_name} is inactive. Review manually before preparing demo.')
                if not customer.city:
                    customer.city = data.city
                if not customer.address:
                    customer.address = data.address
                if not customer.notes:
                    customer.notes = data.notes
                if service and not db.scalar(select(Enquiry.id).where(Enquiry.customer_id == customer.id).limit(1)):
                    add_request(db, customer, service, requirement)
            count = db.scalar(text('SELECT count(*) FROM public.customers WHERE organization_id=:org'), {'org': settings.organization_id})
            if count != 2:
                raise RuntimeError('Expected exactly two customers. Nothing changed.')
            db.commit()
        except Exception:
            db.rollback()
            raise
    print('Demo workspace ready: exactly two customers. Existing employee and inventory data retained.')


if __name__ == '__main__':
    main()
