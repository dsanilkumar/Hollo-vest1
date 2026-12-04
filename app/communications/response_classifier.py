import re

from dataclasses import dataclass


@dataclass(frozen=True)
class ResponseClassification:

    classification: str

    requires_review: bool


def normalize_message(content: str) -> str:

    return " ".join(
        content.casefold().strip().split()
    )


def classify_customer_response(
    content: str
) -> ResponseClassification:

    text = normalize_message(content)
    # Narrow, known spelling variants; preserve negation and opt-out checks.
    text = re.sub(r"\b(?:interseted|intrested|intersted)\b", "interested", text)

    opt_out_patterns = [

        r"^stop[.! ]*$",
        r"\bstop calling me\b",
        r"\bdo not call me\b",
        r"\bdon't call me\b",
        r"\bno more calls\b",

        r"\bunsubscribe\b",

        r"\bopt[\s-]?out\b",

        r"\bdo not contact me\b",

        r"\bdon't contact me\b",

        r"\bstop contacting me\b",

        r"\bstop messaging me\b",

        r"\bstop sending (?:me )?messages\b",

        r"\bremove me from your list\b",

        r"\bno more messages\b",

        r"\bdon't message me\b",

        r"\bdo not message me\b",

        r"మెసేజ్లు పంపవద్దు",

        r"मैसेज मत भेजो",
        r"कॉल मत करो",
        r"ఫోన్ చేయవద్దు"

    ]

    if any(
        re.search(pattern, text)
        for pattern in opt_out_patterns
    ):

        return ResponseClassification(
            classification="opt_out",
            requires_review=False
        )

    negative_patterns = [

        r"\bnot interested\b",

        r"\bno longer interested\b",

        r"\bno thanks\b",

        r"\bnot required\b",

        r"\bdon't need\b",

        r"\bdo not need\b",

        r"\balready purchased\b",

        r"\balready bought\b",
        r"दिलचस्पी नहीं",
        r"ఆసక్తి లేదు",

        r"^no[.! ]*$"

    ]

    if any(
        re.search(pattern, text)
        for pattern in negative_patterns
    ):

        return ResponseClassification(
            classification="not_interested",
            requires_review=True
        )

    contact_patterns = [

        r"\bplease call me\b",

        r"\bcall me\b",

        r"\bcallback\b",

        r"\bcall back\b",

        r"\barrange a meeting\b",

        r"\bschedule a meeting\b",

        r"\bbook an appointment\b",

        r"\bvisit your office\b",

        r"\bvisit the site\b",

        r"\bspeak to someone\b",

        r"\btalk to your team\b",
        r"मुझे कॉल करें",
        r"నాకు ఫోన్ చేయండి"

    ]

    if any(
        re.search(pattern, text)
        for pattern in contact_patterns
    ):

        return ResponseClassification(
            classification="contact_request",
            requires_review=True
        )

    if (
        "?" in text
        or re.match(
            r"^(what|where|when|which|how|can|could|is|are)\b",
            text
        )
        or "more information" in text
        or "more details" in text
    ):

        return ResponseClassification(
            classification="question",
            requires_review=True
        )

    positive_patterns = [

        r"^yes[.! ]*$",

        r"\bi am interested\b",

        r"\bi'm interested\b",

        r"^interested[.! ]*$",

        r"\bwould like to proceed\b",

        r"\bwant to proceed\b",

        r"\bi am ready to proceed\b"

    ]

    if any(
        re.search(pattern, text)
        for pattern in positive_patterns
    ):

        return ResponseClassification(
            classification="interested",
            requires_review=True
        )

    return ResponseClassification(
        classification="unclear",
        requires_review=True
    )