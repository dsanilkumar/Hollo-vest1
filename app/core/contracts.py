from enum import StrEnum

class ServiceType(StrEnum):
    REAL_ESTATE = "real_estate"
    INTERIORS = "interiors"
    CONSTRUCTION = "construction"
    RENOVATION = "renovation"
    ARCHITECTURE = "architecture"
    CONSULTATION = "consultation"

class EnquiryStatus(StrEnum):
    NEW = "new"
    ANALYZING = "analyzing"
    MATCHED = "matched"
    FOLLOW_UP = "follow_up"
    QUALIFIED = "qualified"
    APPROVAL_PENDING = "approval_pending"
    ASSIGNED = "assigned"
    CONVERTED = "converted"
    CLOSED = "closed"

class CommunicationChannel(StrEnum):
    WEBSITE = "website"
    WHATSAPP = "whatsapp"
    PHONE = "phone"
    SMS = "sms"
    EMAIL = "email"

class MessageDirection(StrEnum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"

class ConsentStatus(StrEnum):
    GRANTED = "granted"
    REVOKED = "revoked"