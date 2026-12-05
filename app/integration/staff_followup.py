"""Follow-up drafting and explicit delivery modes. No autonomous outreach."""
import os
import re
from urllib.parse import urlencode, quote

import httpx
from app.core.config import settings

PREFIX = 'staff_followup:'


def email_configured():
    return bool(os.getenv('RESEND_API_KEY') and os.getenv('FOLLOWUP_FROM_EMAIL'))


def generate_draft(service, city, channel):
    """Send only service/city context to the optional AI, not contact details."""
    label = (service or 'service').replace('_', ' ')
    # Only allow simple city strings; do not forward free-form customer notes.
    city = city if city and re.fullmatch(r'[\w .-]{1,80}', city) else ''
    location = f' in {city}' if city else ''
    fallback = (f'Hello, this is the Hollovest team. We are following up on your {label} '
                f'request{location}. Are you still interested, or have your requirements changed? '
                'Please let us know if you would like to speak with a specialist. '
                'If you prefer not to receive further updates, please tell us.')
    if settings.ai_provider != 'groq' or not settings.groq_api_key.get_secret_value():
        return fallback, 'local'
    try:
        with httpx.Client(timeout=min(settings.ai_timeout_seconds, 25)) as client:
            resp = client.post('https://api.groq.com/openai/v1/chat/completions',
                headers={'Authorization': f'Bearer {settings.groq_api_key.get_secret_value()}'},
                json={'model': settings.groq_model, 'messages': [
                    {'role': 'system', 'content': 'Draft a short professional Hollovest customer follow-up. '
                    'Use only the supplied service and city. No invented inventory, prices, bookings, discounts or promises. '
                    'Ask about current interest and provide a way to decline further contact. Return only message text.'},
                    {'role': 'user', 'content': f'Service: {label}; city: {city or "not supplied"}; channel: {channel}'}],
                    'temperature': 0.2, 'max_completion_tokens': 450})
            resp.raise_for_status()
            text = resp.json()['choices'][0]['message']['content'].strip()
            if not 10 <= len(text) <= 2000:
                raise ValueError('Invalid draft length')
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
