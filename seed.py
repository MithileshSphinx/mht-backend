from database import SessionLocal, engine, Base
from models import User

Base.metadata.create_all(bind=engine)
db = SessionLocal()

users = [
    {
        "id": "usr_001",
        "mobile": "9876543210",
        "role": "patient",
        "clinic_id": "clinic_01",
        "dob": "1990-05-15",
        "phone_last4": "3210",
        "is_locked": False,
    },
    {
        "id": "usr_002",
        "mobile": "9876543211",
        "role": "clinician",
        "clinic_id": "clinic_01",
        "dob": "1985-08-20",
        "phone_last4": "3211",
        "is_locked": False,
    },
]

for u in users:
    if not db.query(User).filter(User.id == u["id"]).first():
        db.add(User(**u))
        print("Added", u["id"])
    else:
        print("Exists", u["id"])

db.commit()
db.close()
print("Done")