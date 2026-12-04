import pytest
from app.communications.response_classifier import classify_customer_response

@pytest.mark.parametrize('message, expected', [
    ('YES I AM INTERSETED', 'interested'),
    ('I am not interseted', 'not_interested'),
    ('I am intrested but stop contacting me', 'opt_out'),
    ('Maybe later', 'unclear'),
])
def test_known_spelling_variants(message, expected):
    assert classify_customer_response(message).classification == expected
