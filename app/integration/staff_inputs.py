"""Validated company-supplied contact and request inputs; no consent inference."""
import csv
import io
import re
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.contracts import ServiceType


class StrictInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class ContactInput(StrictInput):
    full_name: str = Field(min_length=1, max_length=150)
    phone: str = Field(min_length=8, max_length=40)
    email: EmailStr | None = None
    preferred_language: Literal['en', 'hi', 'te'] = 'en'

    @field_validator('phone')
    @classmethod
    def normalize_phone(cls, value):
        # Require an explicit country code for international numbers. A bare
        # ten-digit Indian mobile number is normalized for this India deployment.
        value = re.sub(r'[\s().-]', '', value)
        if re.fullmatch(r'[6-9]\d{9}', value):
            value = '+91' + value
        if not re.fullmatch(r'\+[1-9]\d{7,14}', value):
            raise ValueError('Use an international phone number, e.g. +919876543210')
        return value

    @field_validator('email', mode='before')
    @classmethod
    def blank_email(cls, value):
        return value or None


class RequestInput(StrictInput):
    customer_id: UUID
    service_type: ServiceType
    requirement_text: str = Field(min_length=10, max_length=2000)


class PermissionInput(StrictInput):
    channel: Literal['whatsapp', 'email', 'phone']
    granted: bool
    evidence: str = Field(min_length=8, max_length=1000)


class AppointmentInput(StrictInput):
    enquiry_id: UUID
    mode: Literal['branch_visit', 'phone', 'video']
    preferred_at: datetime
    location: str = Field(default='', max_length=200)
    note: str = Field(default='', max_length=1000)

    @model_validator(mode='after')
    def validate_time(self):
        if self.preferred_at.tzinfo is None or self.preferred_at <= datetime.now(timezone.utc):
            raise ValueError('Select a future date with time zone')
        if self.mode == 'branch_visit' and not self.location:
            raise ValueError('Enter the requested branch or city')
        return self


class DraftInput(StrictInput):
    enquiry_id: UUID
    channel: Literal['whatsapp', 'email', 'phone']


class ApprovalInput(StrictInput):
    content: str = Field(min_length=10, max_length=2000)
    mode: Literal['simulation', 'manual', 'email_api']
    confirmed: Literal[True]


class ReplyInput(StrictInput):
    outcome: Literal['interested', 'contact_request', 'not_interested', 'opt_out', 'no_response']
    note: str = Field(min_length=5, max_length=1000)


CSV_COLUMNS = ('full_name', 'phone', 'email', 'preferred_language', 'service_type', 'requirement_text')
MAX_CSV_BYTES = 1024 * 1024
MAX_CSV_ROWS = 1000


def parse_contacts_csv(raw: bytes):
    """Validate the entire file before any database write. Return typed rows."""
    if not raw or len(raw) > MAX_CSV_BYTES:
        raise ValueError('Choose a UTF-8 CSV file up to 1 MB')
    try:
        reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
        fields = [f.strip().lower() for f in (reader.fieldnames or [])]
        if len(set(fields)) != len(fields) or not {'full_name', 'phone'}.issubset(fields):
            raise ValueError('CSV requires unique full_name and phone column headings')
        if set(fields) - set(CSV_COLUMNS):
            raise ValueError('Use the supplied CSV template; unknown columns are not imported')
        reader.fieldnames = fields
        output = []
        for line, row in enumerate(reader, start=2):
            if line > MAX_CSV_ROWS + 1:
                raise ValueError('Maximum 1,000 CSV rows per upload')
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f'Row {line}: incorrect number of columns')
            if not any(v.strip() for v in row.values()):
                continue
            try:
                contact = ContactInput(full_name=row.get('full_name',''), phone=row.get('phone',''),
                    email=row.get('email','').strip() or None, preferred_language=row.get('preferred_language','').strip() or 'en')
                text = row.get('requirement_text','').strip()
                service = row.get('service_type','').strip()
                if bool(text) != bool(service):
                    raise ValueError('Supply both service_type and requirement_text, or leave both empty')
                if text and not 10 <= len(text) <= 2000:
                    raise ValueError('Requirement must contain 10–2,000 characters')
                output.append((contact, ServiceType(service) if service else None, text))
            except (ValueError, TypeError) as exc:
                # Avoid echoing personal data embedded in Pydantic error text.
                raise ValueError(f'Row {line}: invalid contact, service or requirement. Check the CSV template.') from exc
        if not output:
            raise ValueError('CSV contains no contact rows')
        return output
    except (UnicodeError, csv.Error) as exc:
        raise ValueError('The file must be a valid UTF-8 CSV') from exc
