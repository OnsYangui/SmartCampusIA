"""SQLAlchemy models of SA-12 to SA-14, SA-20 and SA-21 (27 tables)."""

from app.models.base import Base
from app.models.catalog import (
    AdmissionCampaign,
    Institution,
    Program,
    ProgramFee,
    ProgramPathway,
    ProgramSpecialty,
    Subject,
)
from app.models.documents import Document, DocumentFragment, DocumentSync
from app.models.equivalences import EquivalenceCourse, EquivalenceFile, EquivalenceRequest
from app.models.interview import EvaluationCriterion, InterviewQuestion
from app.models.people import (
    Application,
    Appointment,
    AuditLog,
    Candidate,
    Consent,
    Conversation,
    InterviewSlot,
    Message,
    MessageCitation,
    MessageTemplate,
    Notification,
    Profile,
    Quiz,
    QuizQuestion,
    Recommendation,
    StateTransition,
    User,
)
from app.models.traces import ChatTrace

__all__ = [
    "ChatTrace",
    "AdmissionCampaign",
    "Application",
    "Appointment",
    "AuditLog",
    "Base",
    "Candidate",
    "Consent",
    "Conversation",
    "Document",
    "DocumentFragment",
    "DocumentSync",
    "EvaluationCriterion",
    "EquivalenceCourse",
    "EquivalenceFile",
    "EquivalenceRequest",
    "Institution",
    "InterviewQuestion",
    "InterviewSlot",
    "Message",
    "MessageCitation",
    "MessageTemplate",
    "Notification",
    "Profile",
    "Program",
    "ProgramFee",
    "ProgramPathway",
    "ProgramSpecialty",
    "Quiz",
    "QuizQuestion",
    "Recommendation",
    "StateTransition",
    "Subject",
    "User",
]
