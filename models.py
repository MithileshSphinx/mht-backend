from sqlalchemy import Column, String, Boolean, Integer, Text, DateTime, ForeignKey
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, index=True)
    mobile = Column(String, nullable=True)
    email = Column(String, nullable=True)
    mrn = Column(String, nullable=True)
    role = Column(String, default="patient")
    clinic_id = Column(String, default="clinic_01")
    dob = Column(String, nullable=False)
    phone_last4 = Column(String, nullable=False)
    is_locked = Column(Boolean, default=False)
    created_at = Column(String, nullable=True)


class Assessment(Base):
    """PHQ-9 / GAD-7 session (in progress or completed)."""
    __tablename__ = "assessments"

    id = Column(String, primary_key=True, index=True)
    user_id = Column(String, index=True, nullable=False)
    type = Column(String, nullable=False)  # PHQ-9 | GAD-7
    status = Column(String, default="in_progress")  # in_progress | completed
    score = Column(Integer, nullable=True)
    band = Column(String, nullable=True)
    message = Column(Text, nullable=True)
    crisis_flag = Column(Boolean, default=False)
    started_at = Column(String, nullable=True)
    completed_at = Column(String, nullable=True)


class AssessmentAnswer(Base):
    __tablename__ = "assessment_answers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(String, index=True, nullable=False)
    question_id = Column(Integer, nullable=False)
    value = Column(Integer, nullable=False)


class Booking(Base):
    __tablename__ = "bookings"

    id = Column(String, primary_key=True, index=True)
    reference = Column(String, nullable=True)
    user_id = Column(String, index=True, nullable=False)
    type = Column(String, nullable=False)
    date = Column(String, nullable=False)  # YYYY-MM-DD
    time = Column(String, nullable=False)  # HH:MM
    reminder = Column(String, default="24h")
    status = Column(String, default="confirmed")
    created_at = Column(String, nullable=True)


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(String, primary_key=True, index=True)
    user_id = Column(String, index=True, nullable=False)
    reason = Column(String, nullable=False)
    priority = Column(String, default="normal")
    status = Column(String, default="open")
    notes = Column(Text, nullable=True)
    assessment_id = Column(String, nullable=True)
    created_at = Column(String, nullable=True)
