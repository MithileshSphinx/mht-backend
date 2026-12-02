from sqlalchemy import Column, String, Boolean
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