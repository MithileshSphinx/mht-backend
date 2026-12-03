import os
import random
import re
import string
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import get_db, engine, Base, SessionLocal
from models import User, Assessment, AssessmentAnswer, Booking, Ticket

load_dotenv()

API_KEY = os.getenv("API_KEY", "mht-dev-key-112233")
UPSTASH_REDIS_URL = os.getenv("UPSTASH_REDIS_URL", "")
UPSTASH_REDIS_TOKEN = os.getenv("UPSTASH_REDIS_TOKEN", "")

_ALLOWED = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE)\b", re.I | re.S)
_FORBIDDEN = re.compile(r"\b(DROP|ALTER|ATTACH|DETACH|PRAGMA)\b", re.I)

MEMORY_STORE: Dict[str, Any] = {}
redis_client = None

try:
    if UPSTASH_REDIS_URL:
        import redis
        redis_client = redis.from_url(
            UPSTASH_REDIS_URL,
            password=UPSTASH_REDIS_TOKEN or None,
            decode_responses=True,
            ssl_cert_reqs=None,
        )
        redis_client.ping()
        print("Redis connected (Upstash)")
    else:
        print("No UPSTASH_REDIS_URL — using in-memory store")
except Exception as e:
    print(f"Redis unavailable ({e}) — using in-memory store")
    redis_client = None


def cache_set(key: str, value: str, ttl: int = 300):
    if redis_client:
        try:
            redis_client.setex(key, ttl, value)
            return
        except Exception as e:
            print(f"Redis set failed: {e}")
    MEMORY_STORE[key] = {"value": value, "exp": datetime.utcnow() + timedelta(seconds=ttl)}


def cache_get(key: str) -> Optional[str]:
    if redis_client:
        try:
            return redis_client.get(key)
        except Exception as e:
            print(f"Redis get failed: {e}")
    item = MEMORY_STORE.get(key)
    if not item:
        return None
    if isinstance(item, dict) and "exp" in item:
        if item["exp"] < datetime.utcnow():
            MEMORY_STORE.pop(key, None)
            return None
        return item["value"]
    return None


def cache_delete(key: str):
    if redis_client:
        try:
            redis_client.delete(key)
        except Exception:
            pass
    MEMORY_STORE.pop(key, None)


SLOT_MAP = {
    0: ["09:00", "10:30", "14:00", "16:00"],
    1: ["09:00", "11:00", "15:00"],
    2: ["10:00", "13:00", "15:30", "17:00"],
    3: ["09:30", "12:00", "14:30"],
    4: ["10:00", "11:30", "16:00"],
    5: ["10:00"],
    6: [],
}

app = FastAPI(title="MHT Phoenix API", version="1.2")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

try:
    Base.metadata.create_all(bind=engine)
except Exception as e:
    print(f"Table create warning: {e}")


def now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


def make_id(prefix: str) -> str:
    stamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    rand = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"{prefix}-{stamp}-{rand}"


def seed_all():
    db = SessionLocal()
    try:
        users = [
            {"id": "usr_001", "mobile": "9876543210", "role": "patient", "clinic_id": "clinic_01", "dob": "1990-05-15", "phone_last4": "3210", "is_locked": False, "mrn": "MRN-1001", "email": "patient1@test.com"},
            {"id": "usr_002", "mobile": "9876543211", "role": "clinician", "clinic_id": "clinic_01", "dob": "1985-08-20", "phone_last4": "3211", "is_locked": False, "mrn": "STAFF-001", "email": "dr.sharma@clinic.com"},
            {"id": "usr_003", "mobile": "9876543212", "role": "patient", "clinic_id": "clinic_01", "dob": "1988-11-22", "phone_last4": "3212", "is_locked": False, "mrn": "MRN-1003", "email": "priya.n@test.com"},
            {"id": "usr_004", "mobile": "9876543213", "role": "patient", "clinic_id": "clinic_01", "dob": "1995-03-08", "phone_last4": "3213", "is_locked": False, "mrn": "MRN-1004", "email": "arjun.k@test.com"},
            {"id": "usr_005", "mobile": "9876543214", "role": "patient", "clinic_id": "clinic_02", "dob": "1979-07-19", "phone_last4": "3214", "is_locked": False, "mrn": "MRN-1005", "email": "meera.s@test.com"},
            {"id": "usr_006", "mobile": "9876543215", "role": "patient", "clinic_id": "clinic_01", "dob": "2001-01-30", "phone_last4": "3215", "is_locked": False, "mrn": "MRN-1006", "email": "rahul.d@test.com"},
            {"id": "usr_007", "mobile": "9876543216", "role": "patient", "clinic_id": "clinic_02", "dob": "1993-09-12", "phone_last4": "3216", "is_locked": False, "mrn": "MRN-1007", "email": "sneha.r@test.com"},
            {"id": "usr_008", "mobile": "9876543217", "role": "patient", "clinic_id": "clinic_01", "dob": "1985-12-05", "phone_last4": "3217", "is_locked": False, "mrn": "MRN-1008", "email": "vikram.p@test.com"},
            {"id": "usr_009", "mobile": "9876543218", "role": "patient", "clinic_id": "clinic_01", "dob": "1998-04-25", "phone_last4": "3218", "is_locked": False, "mrn": "MRN-1009", "email": "ananya.m@test.com"},
            {"id": "usr_010", "mobile": "9876543219", "role": "patient", "clinic_id": "clinic_02", "dob": "1992-08-14", "phone_last4": "3219", "is_locked": False, "mrn": "MRN-1010", "email": "karthik.v@test.com"},
            {"id": "usr_011", "mobile": "9876543220", "role": "patient", "clinic_id": "clinic_01", "dob": "1975-06-03", "phone_last4": "3220", "is_locked": False, "mrn": "MRN-1011", "email": "lakshmi.b@test.com"},
            {"id": "usr_012", "mobile": "9876543221", "role": "patient", "clinic_id": "clinic_01", "dob": "1999-10-17", "phone_last4": "3221", "is_locked": False, "mrn": "MRN-1012", "email": "dev.s@test.com"},
            {"id": "usr_013", "mobile": "9876543222", "role": "patient", "clinic_id": "clinic_02", "dob": "1991-02-28", "phone_last4": "3222", "is_locked": False, "mrn": "MRN-1013", "email": "nisha.a@test.com"},
            {"id": "usr_014", "mobile": "9876543223", "role": "clinician", "clinic_id": "clinic_01", "dob": "1980-03-11", "phone_last4": "3223", "is_locked": False, "mrn": "STAFF-002", "email": "dr.patel@clinic.com"},
            {"id": "usr_015", "mobile": "9876543224", "role": "clinician", "clinic_id": "clinic_02", "dob": "1987-11-09", "phone_last4": "3224", "is_locked": False, "mrn": "STAFF-003", "email": "nurse.rita@clinic.com"},
        ]
        for u in users:
            if not db.query(User).filter(User.id == u["id"]).first():
                row = {k: v for k, v in u.items() if hasattr(User, k)}
                row["created_at"] = now_iso()
                db.add(User(**row))
                print("Seeded user", u["id"])
        db.commit()

        # Demo completed assessments (only if empty)
        if db.query(Assessment).count() == 0:
            demos = [
                ("ASM-DEMO-PHQ9-001", "usr_001", "PHQ-9", 12, "Moderate",
                 "Your score is in the moderate range. Tracking progress and a follow-up can help.",
                 False, {"1": 1, "2": 2, "3": 1, "4": 2, "5": 1, "6": 1, "7": 2, "8": 1, "9": 0}, "2026-11-20T10:15:00Z"),
                ("ASM-DEMO-GAD7-001", "usr_001", "GAD-7", 8, "Mild",
                 "Your score is in the mild range. Continue self-care and monitor how you feel.",
                 False, {"1": 1, "2": 1, "3": 2, "4": 1, "5": 1, "6": 1, "7": 1}, "2026-11-10T09:00:00Z"),
                ("ASM-DEMO-PHQ9-004", "usr_004", "PHQ-9", 6, "Mild",
                 "Your score is in the mild range. Continue self-care and monitor how you feel.",
                 False, {"1": 1, "2": 1, "3": 0, "4": 1, "5": 1, "6": 0, "7": 1, "8": 1, "9": 0}, "2026-11-25T14:30:00Z"),
                ("ASM-DEMO-PHQ9-008", "usr_008", "PHQ-9", 17, "Moderately Severe",
                 "Your score is moderately severe. A follow-up with your care team is recommended.",
                 False, {"1": 2, "2": 2, "3": 2, "4": 2, "5": 1, "6": 2, "7": 2, "8": 2, "9": 0}, "2026-11-28T11:00:00Z"),
                ("ASM-DEMO-PHQ9-012", "usr_012", "PHQ-9", 19, "Moderately Severe",
                 "Your score is moderately severe. A follow-up with your care team is recommended.",
                 True, {"1": 2, "2": 3, "3": 2, "4": 2, "5": 2, "6": 2, "7": 2, "8": 2, "9": 2}, "2026-11-30T16:45:00Z"),
                ("ASM-DEMO-GAD7-007", "usr_007", "GAD-7", 14, "Moderate",
                 "Your score is in the moderate range. A follow-up with your care team is recommended.",
                 False, {"1": 2, "2": 2, "3": 2, "4": 2, "5": 2, "6": 2, "7": 2}, "2026-11-22T08:20:00Z"),
            ]
            for aid, uid, typ, score, band, msg, crisis, answers, completed in demos:
                db.add(Assessment(
                    id=aid, user_id=uid, type=typ, status="completed",
                    score=score, band=band, message=msg, crisis_flag=crisis,
                    started_at=completed, completed_at=completed,
                ))
                for qid, val in answers.items():
                    db.add(AssessmentAnswer(assessment_id=aid, question_id=int(qid), value=int(val)))
            print("Seeded assessments + answers")

        if db.query(Booking).count() == 0:
            for b in [
                ("BK-DEMO-001", "BK-20261208-1030", "usr_001", "PHQ-9", "2026-12-08", "10:30", "24h"),
                ("BK-DEMO-002", "BK-20261209-1100", "usr_004", "GAD-7", "2026-12-09", "11:00", "24h"),
                ("BK-DEMO-003", "BK-20261210-1400", "usr_009", "PHQ-9", "2026-12-10", "14:00", "1h"),
            ]:
                db.add(Booking(
                    id=b[0], reference=b[1], user_id=b[2], type=b[3],
                    date=b[4], time=b[5], reminder=b[6], status="confirmed",
                    created_at=now_iso(),
                ))
            print("Seeded bookings")

        if db.query(Ticket).count() == 0:
            for t in [
                ("TKT-DEMO-001", "usr_012", "crisis_flag", "high", "PHQ-9 item 9 positive — auto ticket", "ASM-DEMO-PHQ9-012"),
                ("TKT-DEMO-002", "usr_010", "callback", "normal", "Patient requested call back", None),
                ("TKT-DEMO-003", "usr_008", "callback", "normal", "Follow-up for moderately severe PHQ-9", "ASM-DEMO-PHQ9-008"),
            ]:
                db.add(Ticket(
                    id=t[0], user_id=t[1], reason=t[2], priority=t[3],
                    status="open", notes=t[4], assessment_id=t[5], created_at=now_iso(),
                ))
            print("Seeded tickets")

        db.commit()
        print(
            "DB ready:",
            f"users={db.query(User).count()},",
            f"assessments={db.query(Assessment).count()},",
            f"answers={db.query(AssessmentAnswer).count()},",
            f"bookings={db.query(Booking).count()},",
            f"tickets={db.query(Ticket).count()}",
        )
    except Exception as e:
        print(f"Seed warning: {e}")
        db.rollback()
    finally:
        db.close()


seed_all()


def require_api_key(x_api_key: Optional[str] = Header(None)):
    if not x_api_key or x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing x-api-key")
    return x_api_key


PHQ9 = [
    {"id": 1, "text": "Little interest or pleasure in doing things"},
    {"id": 2, "text": "Feeling down, depressed, or hopeless"},
    {"id": 3, "text": "Trouble falling or staying asleep, or sleeping too much"},
    {"id": 4, "text": "Feeling tired or having little energy"},
    {"id": 5, "text": "Poor appetite or overeating"},
    {"id": 6, "text": "Feeling bad about yourself — or that you are a failure or have let yourself or your family down"},
    {"id": 7, "text": "Trouble concentrating on things, such as reading the newspaper or watching television"},
    {"id": 8, "text": "Moving or speaking so slowly that other people could have noticed. Or the opposite — being so fidgety or restless that you have been moving around a lot more than usual"},
    {"id": 9, "text": "Thoughts that you would be better off dead, or of hurting yourself in some way"},
]
GAD7 = [
    {"id": 1, "text": "Feeling nervous, anxious, or on edge"},
    {"id": 2, "text": "Not being able to stop or control worrying"},
    {"id": 3, "text": "Worrying too much about different things"},
    {"id": 4, "text": "Trouble relaxing"},
    {"id": 5, "text": "Being so restless that it is hard to sit still"},
    {"id": 6, "text": "Becoming easily annoyed or irritable"},
    {"id": 7, "text": "Feeling afraid, as if something awful might happen"},
]
OPTIONS = [
    {"value": 0, "label": "Not at all"},
    {"value": 1, "label": "Several days"},
    {"value": 2, "label": "More than half the days"},
    {"value": 3, "label": "Nearly every day"},
]


def score_band(assessment_type: str, total: int) -> dict:
    if assessment_type == "PHQ-9":
        if total >= 20:
            return {"band": "Severe", "message": "Your score suggests severe symptoms. Please consider speaking with a care team member."}
        if total >= 15:
            return {"band": "Moderately Severe", "message": "Your score is moderately severe. A follow-up with your care team is recommended."}
        if total >= 10:
            return {"band": "Moderate", "message": "Your score is in the moderate range. Tracking progress and a follow-up can help."}
        if total >= 5:
            return {"band": "Mild", "message": "Your score is in the mild range. Continue self-care and monitor how you feel."}
        return {"band": "Minimal", "message": "Your score is in the minimal range. Keep monitoring how you feel."}
    if total >= 15:
        return {"band": "Severe", "message": "Your score suggests severe anxiety symptoms. Please consider speaking with a care team member."}
    if total >= 10:
        return {"band": "Moderate", "message": "Your score is in the moderate range. A follow-up with your care team is recommended."}
    if total >= 5:
        return {"band": "Mild", "message": "Your score is in the mild range. Continue self-care and monitor how you feel."}
    return {"band": "Minimal", "message": "Your score is in the minimal range. Keep monitoring how you feel."}


# ----- Schemas -----
class AuthVerifyRequest(BaseModel):
    dob: str = Field(..., example="1990-05-15")
    phone_last4: str = Field(..., example="3210")
    channel: str = Field(default="webchat")


class OTPSendRequest(BaseModel):
    challenge_id: str


class OTPVerifyRequest(BaseModel):
    challenge_id: str
    code: str


class RegisterRequest(BaseModel):
    id: Optional[str] = None
    mobile: str = Field(..., example="9876543299")
    dob: str = Field(..., example="1994-06-01")
    phone_last4: Optional[str] = None
    role: str = Field(default="patient")
    clinic_id: str = Field(default="clinic_01")
    email: Optional[str] = None
    mrn: Optional[str] = None


class AssessmentStartRequest(BaseModel):
    user_id: str = Field(..., example="usr_001")
    assessment_type: str = Field(..., example="PHQ-9")


class AssessmentAnswerRequest(BaseModel):
    assessment_id: str
    question_id: int
    value: int = Field(..., ge=0, le=3)


class AssessmentCompleteRequest(BaseModel):
    assessment_id: str


class ScheduleRequest(BaseModel):
    user_id: str = Field(..., example="usr_001")
    assessment_type: str = Field(..., example="PHQ-9")
    date: str = Field(..., example="2026-12-05")
    time: str = Field(..., example="10:30")
    reminder: str = Field(default="24h", example="24h")


class TicketRequest(BaseModel):
    user_id: str = Field(..., example="usr_001")
    reason: str = Field(..., example="crisis_flag")
    priority: str = Field(default="normal", example="high")
    notes: Optional[str] = None
    assessment_id: Optional[str] = None


class AdminSQLRequest(BaseModel):
    sql: str


class AdminUserCreate(BaseModel):
    id: str = Field(..., example="usr_010")
    role: str = Field(default="patient", example="patient")
    mobile: Optional[str] = Field(default=None, example="9876543219")
    dob: str = Field(..., example="1992-03-10")
    phone_last4: str = Field(..., example="3219")
    clinic_id: str = Field(default="clinic_01")
    mrn: Optional[str] = None
    email: Optional[str] = None


# ----- Health -----
@app.get("/mht/v1/health")
def health():
    return {
        "status": "ok",
        "service": "MHT Phoenix API",
        "version": "1.2",
        "redis": "upstash" if redis_client else "memory",
        "db": "sqlite",
    }


@app.get("/")
def root():
    return {"message": "MHT Phoenix API", "docs": "/docs", "admin": "/admin/db"}


# ----- Auth -----
@app.post("/mht/v1/auth/verify")
def auth_verify(body: AuthVerifyRequest, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    user = db.query(User).filter(User.dob == body.dob, User.phone_last4 == body.phone_last4).first()
    if not user:
        return {"matched": False, "attempts_left": 2}
    if getattr(user, "is_locked", False):
        raise HTTPException(status_code=403, detail="Account temporarily locked")
    challenge_id = make_id("CH")
    cache_set(f"challenge:{challenge_id}", user.id, ttl=300)
    return {
        "matched": True,
        "challenge_id": challenge_id,
        "attempts_left": 3,
        "otp_destination_masked": f"•••{body.phone_last4}",
    }


@app.post("/mht/v1/auth/otp/send")
def otp_send(body: OTPSendRequest, _: str = Depends(require_api_key)):
    if not cache_get(f"challenge:{body.challenge_id}"):
        raise HTTPException(status_code=400, detail="Invalid or expired challenge_id")
    otp = f"{random.randint(100000, 999999)}"
    cache_set(f"otp:{body.challenge_id}", otp, ttl=300)
    cache_set(f"otp_attempts:{body.challenge_id}", "0", ttl=300)
    print("=" * 40)
    print(f"MHT DEV OTP for {body.challenge_id}: {otp}")
    print("=" * 40)
    return {"sent": True, "challenge_id": body.challenge_id, "expires_in_seconds": 300}


@app.post("/mht/v1/auth/otp/verify")
def otp_verify(body: OTPVerifyRequest, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    user_id = cache_get(f"challenge:{body.challenge_id}")
    if not user_id:
        raise HTTPException(status_code=400, detail="Invalid or expired challenge_id")
    stored = cache_get(f"otp:{body.challenge_id}")
    if not stored:
        raise HTTPException(status_code=400, detail="OTP expired or not sent")
    attempts = int(cache_get(f"otp_attempts:{body.challenge_id}") or "0")
    if attempts >= 3:
        raise HTTPException(status_code=403, detail="Too many attempts")
    if body.code.strip() != stored:
        attempts += 1
        cache_set(f"otp_attempts:{body.challenge_id}", str(attempts), ttl=300)
        return {"verified": False, "attempts_left": max(0, 3 - attempts)}
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    cache_delete(f"otp:{body.challenge_id}")
    cache_delete(f"challenge:{body.challenge_id}")
    session_token = make_id("SESS")
    cache_set(f"session:{session_token}", f"{user.id}|{user.role}", ttl=3600)
    return {
        "verified": True,
        "session_token": session_token,
        "user": {
            "userId": user.id,
            "role": user.role,
            "clinicId": getattr(user, "clinic_id", "clinic_01"),
            "mobile": user.mobile,
        },
    }


@app.post("/mht/v1/auth/register")
def auth_register(body: RegisterRequest, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    """Patient/staff self-registration — writes to users table (visible in Mock DB)."""
    last4 = body.phone_last4 or (body.mobile[-4:] if body.mobile and len(body.mobile) >= 4 else None)
    if not last4 or len(last4) != 4 or not last4.isdigit():
        raise HTTPException(status_code=400, detail="phone_last4 required (or mobile with 4+ digits)")
    if body.role not in ("patient", "clinician"):
        raise HTTPException(status_code=400, detail="role must be patient or clinician")
    dup = db.query(User).filter(User.dob == body.dob, User.phone_last4 == last4).first()
    if dup:
        raise HTTPException(status_code=409, detail="User already exists for this dob + phone_last4")
    uid = body.id or make_id("USR").replace("USR-", "usr_").lower()[:12]
    if db.query(User).filter(User.id == uid).first():
        uid = make_id("usr").lower()
    u = User(
        id=uid,
        mobile=body.mobile,
        email=body.email,
        mrn=body.mrn,
        role=body.role,
        clinic_id=body.clinic_id or "clinic_01",
        dob=body.dob,
        phone_last4=last4,
        is_locked=False,
        created_at=now_iso(),
    )
    db.add(u)
    db.commit()
    return {
        "registered": True,
        "user": {
            "userId": u.id,
            "role": u.role,
            "dob": u.dob,
            "phone_last4": u.phone_last4,
            "mobile": u.mobile,
            "clinicId": u.clinic_id,
        },
    }


# ----- Assessments (persisted) -----
@app.get("/mht/v1/assessments/available")
def assessments_available(_: str = Depends(require_api_key)):
    return {
        "types": [
            {"id": "PHQ-9", "name": "PHQ-9", "questions": 9},
            {"id": "GAD-7", "name": "GAD-7", "questions": 7},
        ]
    }


@app.post("/mht/v1/assessments/start")
def assessment_start(body: AssessmentStartRequest, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    atype = body.assessment_type.upper().replace(" ", "")
    if atype in ("PHQ9", "PHQ-9"):
        atype, questions = "PHQ-9", PHQ9
    elif atype in ("GAD7", "GAD-7"):
        atype, questions = "GAD-7", GAD7
    else:
        raise HTTPException(status_code=400, detail="assessment_type must be PHQ-9 or GAD-7")
    if not db.query(User).filter(User.id == body.user_id).first():
        raise HTTPException(status_code=404, detail="User not found")
    assessment_id = make_id("ASM")
    row = Assessment(
        id=assessment_id,
        user_id=body.user_id,
        type=atype,
        status="in_progress",
        crisis_flag=False,
        started_at=now_iso(),
    )
    db.add(row)
    db.commit()
    return {
        "assessment_id": assessment_id,
        "type": atype,
        "total_questions": len(questions),
        "questions": questions,
        "options": OPTIONS,
    }


@app.post("/mht/v1/assessments/answer")
def assessment_answer(body: AssessmentAnswerRequest, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    asm = db.query(Assessment).filter(Assessment.id == body.assessment_id).first()
    if not asm or asm.status != "in_progress":
        raise HTTPException(status_code=404, detail="Assessment not found or already completed")
    existing = (
        db.query(AssessmentAnswer)
        .filter(AssessmentAnswer.assessment_id == body.assessment_id, AssessmentAnswer.question_id == body.question_id)
        .first()
    )
    if existing:
        existing.value = body.value
    else:
        db.add(AssessmentAnswer(
            assessment_id=body.assessment_id,
            question_id=body.question_id,
            value=body.value,
        ))
    crisis = False
    if asm.type == "PHQ-9" and body.question_id == 9 and body.value > 0:
        crisis = True
        asm.crisis_flag = True
    db.commit()
    answered = db.query(AssessmentAnswer).filter(AssessmentAnswer.assessment_id == body.assessment_id).count()
    total = 9 if asm.type == "PHQ-9" else 7
    return {
        "saved": True,
        "assessment_id": body.assessment_id,
        "question_id": body.question_id,
        "value": body.value,
        "crisis_flag": crisis,
        "answered": answered,
        "total_questions": total,
        "complete": answered >= total,
    }


@app.post("/mht/v1/assessments/complete")
def assessment_complete(body: AssessmentCompleteRequest, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    asm = db.query(Assessment).filter(Assessment.id == body.assessment_id).first()
    if not asm:
        raise HTTPException(status_code=404, detail="Assessment not found")
    answers = db.query(AssessmentAnswer).filter(AssessmentAnswer.assessment_id == body.assessment_id).all()
    total_q = 9 if asm.type == "PHQ-9" else 7
    if len(answers) < total_q:
        raise HTTPException(status_code=400, detail=f"Incomplete: {len(answers)}/{total_q}")
    total_score = sum(a.value for a in answers)
    band_info = score_band(asm.type, total_score)
    asm.status = "completed"
    asm.score = total_score
    asm.band = band_info["band"]
    asm.message = band_info["message"]
    asm.completed_at = now_iso()
    if any(a.question_id == 9 and a.value > 0 for a in answers) and asm.type == "PHQ-9":
        asm.crisis_flag = True
    db.commit()

    ticket = None
    if asm.crisis_flag:
        tid = make_id("TKT")
        t = Ticket(
            id=tid,
            user_id=asm.user_id,
            reason="crisis_flag",
            priority="high",
            status="open",
            notes="Auto ticket from PHQ-9 item 9",
            assessment_id=asm.id,
            created_at=now_iso(),
        )
        db.add(t)
        db.commit()
        ticket = {
            "ticket_id": tid,
            "user_id": asm.user_id,
            "reason": "crisis_flag",
            "priority": "high",
            "status": "open",
            "assessment_id": asm.id,
            "created_at": t.created_at,
        }

    return {
        "completed": True,
        "assessment_id": asm.id,
        "user_id": asm.user_id,
        "type": asm.type,
        "score": total_score,
        "band": band_info["band"],
        "message": band_info["message"],
        "crisis_flag": asm.crisis_flag,
        "answers": {str(a.question_id): a.value for a in answers},
        "ticket": ticket,
    }


@app.get("/mht/v1/patients/{user_id}/history")
def patient_history(user_id: str, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    items = (
        db.query(Assessment)
        .filter(Assessment.user_id == user_id, Assessment.status == "completed")
        .order_by(Assessment.completed_at.desc())
        .all()
    )
    history = []
    for a in items:
        ans = db.query(AssessmentAnswer).filter(AssessmentAnswer.assessment_id == a.id).all()
        history.append({
            "assessment_id": a.id,
            "type": a.type,
            "score": a.score,
            "band": a.band,
            "message": a.message,
            "crisis_flag": a.crisis_flag,
            "answers": {str(x.question_id): x.value for x in ans},
            "completed_at": a.completed_at,
        })
    return {
        "user_id": user_id,
        "count": len(history),
        "latest": history[0] if history else None,
        "history": history,
    }


# ----- Schedule -----
@app.get("/mht/v1/assessments/slots")
def get_slots(date: str, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    try:
        d = datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")
    if d < datetime.utcnow().date():
        return {"date": date, "slots": [], "message": "Past date"}
    slots = SLOT_MAP.get(d.weekday(), [])
    booked_rows = db.query(Booking).filter(Booking.date == date, Booking.status == "confirmed").all()
    booked = {b.time for b in booked_rows}
    available = [s for s in slots if s not in booked]
    return {"date": date, "slots": available, "closed": len(slots) == 0}


@app.post("/mht/v1/assessments/schedule")
def schedule_assessment(body: ScheduleRequest, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    try:
        d = datetime.strptime(body.date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")
    if d < datetime.utcnow().date():
        raise HTTPException(status_code=400, detail="Cannot book past date")
    allowed = SLOT_MAP.get(d.weekday(), [])
    if body.time not in allowed:
        raise HTTPException(status_code=400, detail="Time slot not available that day")
    taken = db.query(Booking).filter(
        Booking.date == body.date, Booking.time == body.time, Booking.status == "confirmed"
    ).first()
    if taken:
        raise HTTPException(status_code=409, detail="Slot already booked")

    atype = body.assessment_type.upper().replace(" ", "")
    if atype in ("PHQ9", "PHQ-9"):
        atype = "PHQ-9"
    elif atype in ("GAD7", "GAD-7"):
        atype = "GAD-7"
    else:
        raise HTTPException(status_code=400, detail="assessment_type must be PHQ-9 or GAD-7")

    booking_id = make_id("BK")
    ref = f"BK-{body.date.replace('-', '')}-{body.time.replace(':', '')}"
    row = Booking(
        id=booking_id,
        reference=ref,
        user_id=body.user_id,
        type=atype,
        date=body.date,
        time=body.time,
        reminder=body.reminder,
        status="confirmed",
        created_at=now_iso(),
    )
    db.add(row)
    db.commit()
    return {
        "booked": True,
        "booking_id": booking_id,
        "reference": ref,
        "user_id": body.user_id,
        "type": atype,
        "date": body.date,
        "time": body.time,
        "reminder": body.reminder,
        "status": "confirmed",
        "created_at": row.created_at,
    }


@app.get("/mht/v1/patients/{user_id}/bookings")
def patient_bookings(user_id: str, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    items = db.query(Booking).filter(Booking.user_id == user_id).order_by(Booking.date.desc()).all()
    return {
        "user_id": user_id,
        "count": len(items),
        "bookings": [
            {
                "booking_id": b.id,
                "reference": b.reference,
                "user_id": b.user_id,
                "type": b.type,
                "date": b.date,
                "time": b.time,
                "reminder": b.reminder,
                "status": b.status,
                "created_at": b.created_at,
            }
            for b in items
        ],
    }


# ----- Tickets -----
@app.post("/mht/v1/tickets/callback")
def create_ticket(body: TicketRequest, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    tid = make_id("TKT")
    priority = body.priority if body.priority in ("high", "normal") else "normal"
    if body.reason == "crisis_flag":
        priority = "high"
    row = Ticket(
        id=tid,
        user_id=body.user_id,
        reason=body.reason,
        priority=priority,
        status="open",
        notes=body.notes,
        assessment_id=body.assessment_id,
        created_at=now_iso(),
    )
    db.add(row)
    db.commit()
    return {
        "created": True,
        "ticket_id": tid,
        "user_id": body.user_id,
        "reason": body.reason,
        "priority": priority,
        "status": "open",
        "notes": body.notes,
        "assessment_id": body.assessment_id,
        "created_at": row.created_at,
    }


@app.get("/mht/v1/tickets")
def list_tickets(status: Optional[str] = None, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    q = db.query(Ticket)
    if status:
        q = q.filter(Ticket.status == status)
    items = q.order_by(Ticket.created_at.desc()).all()
    return {
        "count": len(items),
        "tickets": [
            {
                "ticket_id": t.id,
                "user_id": t.user_id,
                "reason": t.reason,
                "priority": t.priority,
                "status": t.status,
                "notes": t.notes,
                "assessment_id": t.assessment_id,
                "created_at": t.created_at,
            }
            for t in items
        ],
    }


@app.get("/mht/v1/tickets/{ticket_id}")
def get_ticket(ticket_id: str, db: Session = Depends(get_db), _: str = Depends(require_api_key)):
    t = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return {
        "ticket_id": t.id,
        "user_id": t.user_id,
        "reason": t.reason,
        "priority": t.priority,
        "status": t.status,
        "notes": t.notes,
        "assessment_id": t.assessment_id,
        "created_at": t.created_at,
    }


# ----- Admin Mock DB -----
@app.get("/admin/db", response_class=HTMLResponse)
def admin_db_page():
    path = os.path.join(os.path.dirname(__file__), "admin_db.html")
    if not os.path.isfile(path):
        path = os.path.join(os.getcwd(), "admin_db.html")
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            return HTMLResponse(f.read())
    return HTMLResponse("<h1>admin_db.html missing</h1>", status_code=404)


@app.get("/mht/v1/admin/db/tables")
def admin_tables(_: str = Depends(require_api_key), db: Session = Depends(get_db)):
    rows = db.execute(text(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )).fetchall()
    tables = []
    for (name,) in rows:
        cnt = db.execute(text(f"SELECT COUNT(*) FROM [{name}]")).scalar()
        tables.append({"table": name, "rows": cnt})
    return {"tables": tables}


@app.post("/mht/v1/admin/db/sql")
def admin_sql(body: AdminSQLRequest, _: str = Depends(require_api_key), db: Session = Depends(get_db)):
    sql = (body.sql or "").strip().rstrip(";")
    if not sql:
        raise HTTPException(status_code=400, detail="Empty SQL")
    if not _ALLOWED.search(sql):
        raise HTTPException(status_code=400, detail="Only SELECT, INSERT, UPDATE, DELETE allowed")
    if _FORBIDDEN.search(sql):
        raise HTTPException(status_code=400, detail="Forbidden statement")
    if ";" in sql:
        raise HTTPException(status_code=400, detail="One statement only")
    upper = sql.lstrip().upper()
    try:
        result = db.execute(text(sql))
        if upper.startswith("SELECT"):
            mappings = result.mappings().all()
            cols = list(mappings[0].keys()) if mappings else []
            rows = [[m[c] for c in cols] for m in mappings]
            return {"columns": cols, "rows": rows, "count": len(rows)}
        db.commit()
        return {"statement": upper.split()[0], "changed": result.rowcount if result.rowcount is not None else 0}
    except HTTPException:
        raise
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/mht/v1/admin/users")
def admin_create_user(body: AdminUserCreate, _: str = Depends(require_api_key), db: Session = Depends(get_db)):
    if body.role not in ("patient", "clinician"):
        raise HTTPException(status_code=400, detail="role must be patient or clinician")
    if len(body.phone_last4) != 4 or not body.phone_last4.isdigit():
        raise HTTPException(status_code=400, detail="phone_last4 must be 4 digits")
    if db.query(User).filter(User.id == body.id).first():
        raise HTTPException(status_code=409, detail="User id already exists")
    if db.query(User).filter(User.dob == body.dob, User.phone_last4 == body.phone_last4).first():
        raise HTTPException(status_code=409, detail="Another user already has this dob + phone_last4")
    u = User(
        id=body.id,
        mobile=body.mobile,
        email=body.email,
        mrn=body.mrn,
        role=body.role,
        clinic_id=body.clinic_id or "clinic_01",
        dob=body.dob,
        phone_last4=body.phone_last4,
        is_locked=False,
        created_at=now_iso(),
    )
    db.add(u)
    db.commit()
    return {"created": True, "id": u.id, "role": u.role, "dob": u.dob, "phone_last4": u.phone_last4, "mobile": u.mobile}


@app.get("/mht/v1/admin/users")
def admin_list_users(_: str = Depends(require_api_key), db: Session = Depends(get_db)):
    users = db.query(User).all()
    return {
        "count": len(users),
        "users": [
            {
                "id": u.id,
                "role": u.role,
                "mobile": u.mobile,
                "dob": u.dob,
                "phone_last4": u.phone_last4,
                "clinic_id": u.clinic_id,
                "mrn": u.mrn,
                "is_locked": u.is_locked,
            }
            for u in users
        ],
    }
