"""Follow-up drafting and explicit delivery modes. No autonomous outreach."""
import os
import re
from urllib.parse import urlencode, quote

import httpx
from app.core.config import settings

PREFIX = 'staff_followup:'


def email_configured():
    return bool(os.getenv('RESEND_API_KEY') and os.getenv('FOLLOWUP_FROM_EMAIL'))


def generate_draft(service, city, channel, *, context=None):
    """Send only structured service context to the optional AI, not contact details."""
    label = (service or 'service').replace('_', ' ')

    city = city if city and re.fullmatch(r'[\w .-]{1,80}', city) else ''
    location = f' in {city}' if city else ''
    fallback = (f'Hello, this is the Hollovest team. We are following up on your {label} '
                f'request{location}. Are you still interested, or have your requirements changed? '
                'Please let us know if you would like to speak with a specialist. '
                'If you prefer not to receive further updates, please tell us.')

    from app.customer.ai.service_guidance import service_questions
    facts = []
    for key, label_text in (("budget_max", "maximum budget (INR)"), ("area_sqft", "area (sq ft)"), ("timeline_days", "timeline (days)")):
        value = (context or {}).get(key)
        if value is not None and re.fullmatch(r"\d+(?:\.\d+)?", str(value)):
            facts.append(f"{label_text}: {value}")
    for key, label_text in (('location', 'locality'), ('property_type', 'property type'), ('intent', 'intent')):
        value = (context or {}).get(key)
        if value and re.fullmatch(r'[\w .-]{1,100}', str(value)):
            facts.append(f'{label_text}: {value}')
    questions = service_questions(service)
    if facts:
        fallback = fallback.replace("Are you still interested", "Our recorded requirements include " + "; ".join(facts) + ". Are you still interested")
    if questions:
        fallback += " " + questions[0]
    if settings.ai_provider != 'groq' or not settings.groq_api_key.get_secret_value():
        return fallback, 'local'
    try:
        with httpx.Client(timeout=min(settings.ai_timeout_seconds, 25)) as client:
            resp = client.post('https://api.groq.com/openai/v1/chat/completions',
                headers={'Authorization': f'Bearer {settings.groq_api_key.get_secret_value()}'},
                json={'model': settings.groq_model, 'messages': [
                    {'role': 'system', 'content': 'Draft a short professional Hollovest customer follow-up. '
                    'Use only supplied service, city and structured requirement facts. Ask one relevant service-specific question; do not imply confirmed inventory or a quotation. No invented inventory, prices, bookings, discounts or promises. '
                    'Ask about current interest and provide a way to decline further contact. Return only message text.'},
                    {'role': 'user', 'content': f'Service: {label}; city: {city or "not supplied"}; channel: {channel}; recorded facts: {"; ".join(facts) or "unknown"}; possible clarification: {questions[0] if questions else "confirm current needs"}'}],
                    'temperature': 0.2, 'max_completion_tokens': 450})
            resp.raise_for_status()
            choice = resp.json()['choices'][0]
            text = choice['message']['content'].strip()
            if choice.get('finish_reason') == 'length' or not text.endswith(('.', '?', '!', '।')):
                raise ValueError('Incomplete AI draft')
            if not 10 <= len(text) <= 2000:
                raise ValueError('Invalid draft length')


            supplied = re.findall(r"\d+(?:\.\d+)?", "; ".join(facts))
            from decimal import Decimal
            permitted = {Decimal(v) for v in supplied}
            emitted = re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))
            if any(Decimal(v) not in permitted for v in emitted):
                raise ValueError('Ungrounded numeric claim in draft')
            return text, 'groq' 
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return fallback, 'local'


def manual_link(channel, recipient, content):
    if channel == 'whatsapp':
        if not re.fullmatch(r'\+[1-9]\d{7,14}', recipient):
            raise ValueError('WhatsApp requires an international phone number')
        return f'https://wa.me/{recipient[1:]}?{urlencode({"text": content})}'
    if channel == 'email':
        return 'mailto:' + quote(recipient, safe='@.+-') + '?' + urlencode({'subject': 'Hollovest follow-up', 'body': content}, quote_via=quote)
    if channel == 'phone':
        if not re.fullmatch(r'\+[1-9]\d{7,14}', recipient):
            raise ValueError('Phone requires an international number')
        return 'tel:' + recipient
    raise ValueError('Unsupported delivery channel')


def submit_email(dispatch_id, recipient, content):
    """Optional HTTPS email provider. Acceptance is not a delivery receipt."""
    if not email_configured():
        raise ValueError('Email provider is not configured')
    with httpx.Client(timeout=20) as client:
        response = client.post('https://api.resend.com/emails', headers={
            'Authorization': 'Bearer ' + os.environ['RESEND_API_KEY'],
            'Idempotency-Key': 'hollovest-followup-' + str(dispatch_id),
        }, json={'from': os.environ['FOLLOWUP_FROM_EMAIL'], 'to': [recipient],
                 'subject': 'Hollovest follow-up', 'text': content})
        response.raise_for_status()
        external_id = response.json()['id']
        if not isinstance(external_id, str) or not external_id or len(external_id) > 255:
            raise ValueError('Invalid provider response')
        return external_id
