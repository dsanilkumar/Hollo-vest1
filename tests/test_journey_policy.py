from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from app.journey.policy import IST, follow_up_schedule, within_follow_up_window, voice_opening, voice_reply, follow_up_message
from app.communications.response_classifier import classify_customer_response


def test_schedule_starts_next_indian_calendar_day():
    start = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
    dates = follow_up_schedule(start)
    assert dates[0].astimezone(IST).isoformat() == '2026-12-05T10:00:00+05:30'
    assert dates[1] - dates[0] == dates[2] - dates[1] == timedelta(days=1)


def test_schedule_rejects_naive_timestamp():
    with pytest.raises(ValueError):
        follow_up_schedule(datetime(2026, 12, 3))


def test_contact_window():
    start = datetime(2026, 12, 4, 4, 30, tzinfo=timezone.utc)
    assert not within_follow_up_window(start, start-timedelta(seconds=1))
    assert within_follow_up_window(start, start)
    assert within_follow_up_window(start, start+timedelta(hours=7, minutes=59))
    assert not within_follow_up_window(start, start+timedelta(hours=8))


@pytest.mark.parametrize('message', ['STOP', 'Please stop calling me', "Don't call me", 'No more calls'])
def test_voice_opt_out_patterns(message):
    assert classify_customer_response(message).classification == 'opt_out'


@pytest.mark.parametrize('classification', ['interested','contact_request','not_interested','opt_out'])
def test_voice_terminal_responses(classification):
    reply, done = voice_reply(classification, [], 1)
    assert reply and done


def test_voice_does_not_invent_inventory():
    reply, done = voice_reply('question', [], 1)
    assert 'cannot confirm real inventory' in reply and not done


def test_voice_uses_saved_questions():
    reply, done = voice_reply('unclear', ['What is your budget?'], 1)
    assert 'What is your budget?' in reply and not done
    assert voice_reply('unclear', [], 8)[1]


def test_voice_opening_is_disclosed():
    text = voice_opening(SimpleNamespace(service_type='real_estate', city='Bengaluru'), 3)
    assert 'simulation' in text and 'Bengaluru' in text and 'final scheduled follow-up' in text


def test_follow_up_messages_distinct_and_simulated():
    messages = [follow_up_message(day) for day in (1, 2, 3)]
    assert len(set(messages)) == 3
    assert all(m.startswith('SIMULATION ONLY') and 'STOP' in m for m in messages)
