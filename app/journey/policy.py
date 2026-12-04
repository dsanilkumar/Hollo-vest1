from datetime import datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), 'IST')
TERMINAL_ENQUIRIES = {'closed', 'converted', 'assigned'}
FOLLOW_UP_PREFIX = 'follow_up_day_'


def utc_now():
    return datetime.now(timezone.utc)


def follow_up_schedule(now: datetime) -> list[datetime]:
    if now.tzinfo is None:
        raise ValueError('Timezone-aware timestamp required')
    tomorrow = now.astimezone(IST).date() + timedelta(days=1)
    return [datetime.combine(tomorrow + timedelta(days=i), time(10), IST).astimezone(timezone.utc) for i in range(3)]


def within_follow_up_window(scheduled: datetime, now: datetime) -> bool:
    # Persisted timestamps represent UTC; SQLite compatibility runs may return naive values.
    scheduled = scheduled if scheduled.tzinfo else scheduled.replace(tzinfo=timezone.utc)
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    return scheduled <= now < scheduled + timedelta(hours=8)


def voice_opening(enquiry, day=None):
    service = (enquiry.service_type or 'consultation').replace('_', ' ')
    location = f' in {enquiry.city}' if enquiry.city else ''
    follow_up = {1: 'This is your first scheduled follow-up. ', 2: 'This is your second scheduled follow-up. ', 3: 'This is your final scheduled follow-up. '}.get(day, '')
    return (f'Hello. I am the Hollovest automated assistant in a local voice simulation. '
            f'{follow_up}We received your {service} enquiry{location}. '
            'Are you interested in discussing your requirement with our team, or do you need more information? '
            'You may say stop at any time.')


def voice_reply(classification: str, questions: list[str], turn_number: int) -> tuple[str, bool]:
    terminal = {
        'opt_out': 'Your telephone follow-up permission has been withdrawn. No further automated follow-up will be scheduled for this enquiry.',
        'not_interested': 'Thank you for letting us know. We will stop automated follow-ups for this enquiry.',
        'interested': 'Thank you. Your interest has been recorded for team leader review. This is a simulation and no call or appointment has been arranged.',
        'contact_request': 'Your request for human assistance has been recorded for team leader review. No callback is booked automatically.',
    }
    if classification in terminal:
        return terminal[classification], True
    if turn_number >= 8:
        return 'Thank you. This simulation is complete. You can request a consultation in your customer workspace.', True
    if classification == 'question':
        return 'Please review the saved recommendation in your workspace. I cannot confirm real inventory, prices or availability in this simulation. Would you like a team member to assist?', False
    if questions and turn_number <= len(questions):
        return questions[turn_number - 1] + ' You may also ask for human assistance or say stop.', False
    return 'I have recorded your response. Would you like more information, human assistance, or to stop follow-ups?', False


def follow_up_message(day: int) -> str:
    messages = {
        1: 'Your enquiry has been reviewed. Please check your customer workspace. Would you like assistance with your requirement?',
        2: 'We are checking whether you need further information about your enquiry. Would you like to speak with our team?',
        3: 'This is our final scheduled follow-up for your enquiry. If you are interested, please request a consultation in your workspace.',
    }
    return 'SIMULATION ONLY — NOT SENT TO WHATSAPP\n\nIvory Construction\n\n' + messages[day] + '\n\nReply STOP to withdraw WhatsApp permission.'
