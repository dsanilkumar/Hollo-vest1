import re

from decimal import Decimal

from app.core.contracts import ServiceType

from app.customer.schemas.requirement import (
    ExtractedRequirement
)


NUMBER = r"\d[\d,]*(?:\.\d+)?"


def to_decimal(value: str) -> Decimal:

    return Decimal(
        value.replace(",", "")
    )


def money_value(
    number: str,
    unit: str | None
) -> Decimal:

    amount = to_decimal(number)

    multipliers = {
        "crore": 10000000,
        "cr": 10000000,
        "lakh": 100000,
        "lac": 100000,
        "thousand": 1000
    }

    multiplier = multipliers.get(
        (unit or "").lower(),
        1
    )

    return amount * multiplier


def detect_service(
    text: str,
    service_hint: str | None
):

    if service_hint:

        return ServiceType(service_hint)

    rules = [
        (
            ServiceType.INTERIORS,
            r"\b(interior|interiors|modular kitchen|furnishing|wardrobe|false ceiling|space planning)\b"
        ),
        (
            ServiceType.RENOVATION,
            r"\b(renovate|renovation|remodel|refurbish|refurbishment)\b"
        ),
        (
            ServiceType.CONSTRUCTION,
            r"\b(construct|construction|build a house|build a home|build a villa|civil works|building construction)\b"
        ),
        (
            ServiceType.ARCHITECTURE,
            r"\b(architecture|architect|architectural|floor plan|building plans)\b"
        ),
        (
            ServiceType.REAL_ESTATE,
            r"\b(plot|land|property|apartment|flat|villa|house)\b"
        ),
        (
            ServiceType.CONSULTATION,
            r"\b(consultation|consult)\b"
        )
    ]

    for service, pattern in rules:

        if re.search(pattern, text, re.IGNORECASE):

            return service

    return None


def detect_intent(text: str):

    rules = [
        ("rent", r"\b(rent|rental|lease)\b"),
        ("purchase", r"\b(buy|purchase)\b"),
        ("renovate", r"\b(renovate|renovation|remodel|refurbish|refurbishment)\b"),
        ("build", r"\b(build|construct|construction)\b"),
        ("design", r"\b(design|designing|interiors)\b"),
        ("consult", r"\b(consult|consultation)\b")
    ]

    for intent, pattern in rules:

        if re.search(pattern, text):

            return intent

    return None


def detect_property_type(text: str):

    rules = [
        ("residential plot", r"\bresidential plot\b"),
        ("commercial plot", r"\bcommercial plot\b"),
        ("plot", r"\b(plot|land)\b"),
        ("apartment", r"\b(apartment|flat)\b"),
        ("villa", r"\bvilla\b"),
        ("independent house", r"\b(house|independent home)\b"),
        ("commercial property", r"\bcommercial property\b")
    ]

    for name, pattern in rules:

        if re.search(pattern, text):

            return name

    return None


def detect_city(text: str):

    cities = {
        "bengaluru": "Bengaluru",
        "bangalore": "Bengaluru",
        "benagluru": "Bengaluru",
        "bangaluru": "Bengaluru",
        "anantapur": "Anantapur",
        "ananthapur": "Anantapur",
        "hyderabad": "Hyderabad",
        "chennai": "Chennai",
        "mumbai": "Mumbai",
        "pune": "Pune",
        "delhi": "Delhi",
        "kurnool": "Kurnool",
        "tirupati": "Tirupati",
        "vijayawada": "Vijayawada",
        "visakhapatnam": "Visakhapatnam",
        "mysore": "Mysuru",
        "mysuru": "Mysuru"
    }

    matches = {
        city
        for keyword, city in cities.items()
        if re.search(
            rf"\b{re.escape(keyword)}\b",
            text
        )
    }

    if len(matches) == 1:

        return matches.pop()

    return None


def detect_location(text: str):

    text = re.sub(r"\bindranagr\b|\bindranagar\b", "indiranagar", text)

    locations = [
        "Indiranagar",
        "Ram Nagar",
        "Whitefield",
        "Electronic City",
        "Hebbal",
        "Koramangala",
        "Sarjapur",
        "Gachibowli",
        "Kondapur",
        "Kukatpally",
        "Madhapur",
        "HITEC City",
        "Jubilee Hills",
        "Banjara Hills"
    ]

    matches = [
        location
        for location in locations
        if re.search(
            rf"\b{re.escape(location.lower())}\b",
            text
        )
    ]

    if len(matches) == 1:

        return matches[0]

    return None


def detect_budget(text: str):

    if re.search(
        r"[$€£]|\b(usd|eur|gbp|aed)\b",
        text
    ):
        return None, None

    unit = r"crore|cr|lakh|lac|thousand"

    range_pattern = (
        rf"({NUMBER})\s*({unit})?\s*"
        rf"(?:to|and|[-–])\s*"
        rf"(?:₹|rs\.?|inr)?\s*"
        rf"({NUMBER})\s*({unit})\b"
    )

    match = re.search(
        range_pattern,
        text
    )

    if match:

        first_unit = match.group(2) or match.group(4)

        minimum = money_value(
            match.group(1),
            first_unit
        )

        maximum = money_value(
            match.group(3),
            match.group(4)
        )

        if minimum <= maximum:

            return minimum, maximum

        return None, None

    amount_pattern = (
        rf"({NUMBER})\s*({unit})\b"
    )

    matches = list(
        re.finditer(amount_pattern, text)
    )

    if len(matches) == 1:

        match = matches[0]

        amount = money_value(
            match.group(1),
            match.group(2)
        )

        prefix = text[
            max(0, match.start() - 45):match.start()
        ]

        if re.search(
            r"(minimum|at least|starting from|above)\s*(?:₹|rs\.?)?\s*$",
            prefix
        ):

            return amount, None

        return None, amount

    currency_pattern = (
        rf"(?:₹|rs\.?|inr)\s*({NUMBER})(?![\d,.])"
    )

    matches = list(
        re.finditer(currency_pattern, text)
    )

    if len(matches) == 1:

        return None, to_decimal(
            matches[0].group(1)
        )

    bare_budget = re.search(rf"\b(?:budget|maximum budget|budget of|budget is)\s*(?:of|is|:|up to|around)?\s*({NUMBER})(?![\d,.])", text)
    if bare_budget:
        suffix = text[bare_budget.end():].lstrip()
        if not re.match(r"(?:sq\s*ft|sqft|square|acres?|days?|weeks?|months?|years?|floors?|bhk)\b", suffix):
            return None, to_decimal(bare_budget.group(1))
    return None, None


def detect_area(text: str):

    pattern = (
        rf"({NUMBER})\s*"
        r"(sq\s*ft|sqft|square feet|sq\.?\s*feet|"
        r"ft²|sq\s*yd|sqyd|square yards|"
        r"sq\s*m|sqm|square meters|square metres|"
        r"acres?)\b"
    )

    matches = list(
        re.finditer(pattern, text)
    )

    if len(matches) != 1:

        return None

    match = matches[0]

    amount = to_decimal(
        match.group(1)
    )

    unit = re.sub(
        r"[\s.]",
        "",
        match.group(2)
    )

    if unit in {
        "sqyd",
        "squareyards"
    }:

        amount *= Decimal("9")

    elif unit in {
        "sqm",
        "squaremeters",
        "squaremetres"
    }:

        amount *= Decimal("10.7639")

    elif unit in {
        "acre",
        "acres"
    }:

        amount *= Decimal("43560")

    if amount <= 0:

        return None

    return amount.quantize(
        Decimal("0.01")
    )


def detect_timeline(text: str):

    numbers = {
        "one": "1",
        "two": "2",
        "three": "3",
        "four": "4",
        "five": "5",
        "six": "6",
        "seven": "7",
        "eight": "8",
        "nine": "9",
        "ten": "10",
        "twelve": "12"
    }

    for word, number in numbers.items():

        text = re.sub(
            rf"\b{word}\b",
            number,
            text
        )

    matches = list(
        re.finditer(
            r"\b(?:within|in|after|by)\s+"
            r"(\d+)\s*"
            r"(day|week|month|year)s?\b",
            text
        )
    )

    if len(matches) != 1:

        return None

    match = matches[0]

    number = int(
        match.group(1)
    )

    multipliers = {
        "day": 1,
        "week": 7,
        "month": 30,
        "year": 365
    }

    days = number * multipliers[
        match.group(2)
    ]

    return days if 0 < days <= 36500 else None


def detect_bedrooms(text: str):

    match = re.search(
        r"\b(\d+)\s*(?:bhk|bedrooms?)\b",
        text
    )

    if match:

        count = int(
            match.group(1)
        )

        if 1 <= count <= 100:

            return count

    return None


def explicit_service_details(text, service):
    patterns = {
        ServiceType.CONSTRUCTION: (r"\b(?:\d+|one|two|three|four|five|six)[ -]+(?:floors?|storeys?|stories)\b", r"\bturnkey construction\b", r"\b(?:electrical and plumbing|site supervision|foundation work)\b"),
        ServiceType.INTERIORS: (r"\b(?:modular kitchen|wardrobes?|false ceiling|living room furniture|space planning)\b",),
        ServiceType.RENOVATION: (r"\b(?:flooring|bathrooms?|electrical work|kitchen renovation|painting|plumbing)\b",),
        ServiceType.ARCHITECTURE: (r"\b(?:floor plans?|approval drawings?|concept drawings?|3d plans?|architectural drawings?)\b",),
        ServiceType.CONSULTATION: (r"\b(?:site feasibility|feasibility assessment|property consultation)\b",),
    }
    matches = []
    for pattern in patterns.get(service, ()):
        for match in re.finditer(pattern, text, re.IGNORECASE):
            value = match.group(0)
            if value not in matches:
                matches.append(value)
    return matches[:15]


def extract_local(
    requirement_text: str,
    service_hint: str | None = None
) -> ExtractedRequirement:

    text = requirement_text.lower()

    budget_min, budget_max = detect_budget(text)

    area = detect_area(text)

    if budget_min is not None:

        if budget_min > Decimal("9999999999999.99"):

            budget_min = None

    if budget_max is not None:

        if budget_max > Decimal("9999999999999.99"):

            budget_max = None

    if area is not None:

        if area > Decimal("9999999999.99"):

            area = None

    service = detect_service(text, service_hint)
    return ExtractedRequirement(
        service_type=service,

        intent=detect_intent(text),

        property_type=detect_property_type(text),

        city=detect_city(text),

        location=detect_location(text),

        budget_min=budget_min,

        budget_max=budget_max,

        area_sqft=area,

        timeline_days=detect_timeline(text),

        bedrooms=detect_bedrooms(text),
        additional_requirements=explicit_service_details(text, service)
    )