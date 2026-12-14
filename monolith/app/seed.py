"""Fill the database with mock data for demos: students, applications in every status,
dormitories with rooms on several floors, and placements.

    python -m app.seed --password <password for every mock account>
    python -m app.seed --clear

Mock accounts use @seed.example.com addresses and mock dormitories end in "(демо)";
--clear removes exactly those, so it can be run again. The data is the same every run.
"""

import argparse
import random
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (every model, so foreign keys resolve)
from app.db import SessionLocal
from app.modules.applications.models import Application, ApplicationStatus, ApplicationStatusHistory
from app.modules.dormitories.models import Dormitory, Placement, Room
from app.modules.identity.models import Role, StudentProfile, User
from app.modules.identity.security import hash_password
from app.modules.notifications.models import Notification
from app.modules.notifications.service import MESSAGES

S = ApplicationStatus
DOMAIN = "seed.example.com"
DEMO = "(демо)"

# Name, address, floors, rooms per floor, beds per room.
DORMITORIES = [
    (f"Блок 58 {DEMO}", "Студентски град, ул. Акад. Стефан Младенов", 4, 6, (2, 3)),
    (f"Блок 61 {DEMO}", "Студентски град, ул. Йордан Йосифов", 3, 5, (3,)),
    (f"Блок 8 {DEMO}", "ж.к. Дървеница", 2, 4, (2, 4)),
]

# How many students end in each status; approved ones are placed while beds last.
STATUSES = [S.APPROVED] * 80 + [S.UNDER_REVIEW] * 6 + [S.SUBMITTED] * 5 + [
    S.NEEDS_CORRECTION] * 4 + [S.REJECTED] * 3 + [S.DRAFT] * 2

MALE = ["Иван", "Георги", "Димитър", "Николай", "Петър", "Христо", "Стоян", "Александър", "Мартин", "Калоян"]
FEMALE = ["Мария", "Елена", "Десислава", "Габриела", "Виктория", "Ива", "Радослава", "Теодора", "Никол", "Яна"]
SURNAMES = ["Иванов", "Петров", "Георгиев", "Димитров", "Николов", "Стоянов", "Христов", "Василев", "Колев", "Тодоров"]
SPECIALTIES = [
    "Компютърни системи и технологии", "Информационни технологии", "Електротехника",
    "Машинно инженерство", "Индустриален мениджмънт", "Телекомуникации", "Автоматика",
]
CITIES = ["Пловдив", "Варна", "Бургас", "Русе", "Стара Загора", "Плевен", "Благоевград", "Велико Търново", "Хасково", "Видин"]
CORRECTIONS = ["Липсва уверение за студентски статус.", "Адресът не съвпада с документите.",
               "Качете четим скан на уверението."]
REJECTIONS = ["Постоянният адрес е в София.", "Няма свободни места за този курс.",
              "Студентът не е редовно обучение."]


def clear(db: Session) -> None:
    users = select(User.id).where(User.email.like(f"%@{DOMAIN}"))
    applications = select(Application.id).where(Application.student_id.in_(users))
    rooms = select(Room.id).join(Dormitory).where(Dormitory.name.like(f"%{DEMO}"))
    db.execute(delete(Notification).where(Notification.recipient_id.in_(users)))
    db.execute(delete(Placement).where(or_(Placement.student_id.in_(users), Placement.room_id.in_(rooms))))
    db.execute(delete(ApplicationStatusHistory).where(ApplicationStatusHistory.application_id.in_(applications)))
    db.execute(delete(Application).where(Application.id.in_(applications)))
    db.execute(delete(User).where(User.email.like(f"%@{DOMAIN}")))  # profiles and sessions cascade
    db.execute(delete(Room).where(Room.id.in_(rooms)))
    db.execute(delete(Dormitory).where(Dormitory.name.like(f"%{DEMO}")))


def seed(db: Session, password: str) -> dict[str, int]:
    rnd = random.Random(58)
    now = datetime.now(UTC)
    password_hash = hash_password(password)
    # Rows per table, inserted in this order so foreign keys are satisfied.
    rows: dict[type, list] = {t: [] for t in (User, StudentProfile, Dormitory, Room, Application,
                                              ApplicationStatusHistory, Notification, Placement)}

    admin = User(id=uuid.uuid4(), email=f"admin@{DOMAIN}", password_hash=password_hash, full_name="Демо Администратор",
                 role=Role.ADMIN)
    rows[User].append(admin)

    beds: list[Room] = []
    for name, address, floors, per_floor, sizes in DORMITORIES:
        dormitory = Dormitory(id=uuid.uuid4(), name=name, address=address)
        rows[Dormitory].append(dormitory)
        for floor in range(1, floors + 1):
            for n in range(1, per_floor + 1):
                room = Room(id=uuid.uuid4(), dormitory_id=dormitory.id, number=f"{floor}{n:02d}",
                            capacity=rnd.choice(sizes))
                rows[Room].append(room)
                beds += [room] * room.capacity
    rnd.shuffle(beds)

    counts = {"students": 0, "placements": 0}
    for i, final in enumerate(STATUSES):
        female = i % 2 == 1
        first = rnd.choice(FEMALE if female else MALE)
        surname = rnd.choice(SURNAMES) + ("а" if female else "")
        student = User(id=uuid.uuid4(), email=f"student{i + 1:02d}@{DOMAIN}", password_hash=password_hash,
                       full_name=f"{first} {surname}", phone=f"08{rnd.randint(7, 9)}{rnd.randint(1000000, 9999999)}")
        profile = StudentProfile(user_id=student.id, faculty_number=f"9{26000 + i:07d}",
                                 specialty=rnd.choice(SPECIALTIES), course=rnd.randint(1, 4),
                                 permanent_address=f"{rnd.choice(CITIES)}, ул. {rnd.choice(SURNAMES)}ска {rnd.randint(1, 80)}")
        rows[User].append(student)
        rows[StudentProfile].append(profile)
        counts["students"] += 1

        created = now - timedelta(days=rnd.randint(20, 60), hours=rnd.randint(0, 23))
        application = Application(id=uuid.uuid4(), student_id=student.id, status=final, created_at=created)
        rows[Application].append(application)

        # Walk the status machine up to the final status, with a history row per step.
        steps = [(None, S.DRAFT, student)]
        if final != S.DRAFT:
            steps.append((S.DRAFT, S.SUBMITTED, student))
        if final == S.NEEDS_CORRECTION:
            steps += [(S.SUBMITTED, S.UNDER_REVIEW, admin), (S.UNDER_REVIEW, S.NEEDS_CORRECTION, admin)]
        elif final in (S.UNDER_REVIEW, S.APPROVED, S.REJECTED):
            steps.append((S.SUBMITTED, S.UNDER_REVIEW, admin))
            if final != S.UNDER_REVIEW:
                steps.append((S.UNDER_REVIEW, final, admin))

        when = created
        for from_status, to_status, actor in steps:
            reason = None
            if to_status == S.NEEDS_CORRECTION:
                reason = application.admin_note = rnd.choice(CORRECTIONS)
            elif to_status == S.REJECTED:
                reason = application.decision_reason = rnd.choice(REJECTIONS)
            if to_status == S.SUBMITTED:
                application.submitted_at = when
                application.applicant_snapshot = {
                    "full_name": student.full_name, "email": student.email, "phone": student.phone,
                    "faculty_number": profile.faculty_number, "specialty": profile.specialty,
                    "course": profile.course, "permanent_address": profile.permanent_address,
                }
            rows[ApplicationStatusHistory].append(ApplicationStatusHistory(application_id=application.id, from_status=from_status,
                                            to_status=to_status, changed_by=actor.id, reason=reason, changed_at=when))
            if actor is admin:
                message = MESSAGES[to_status] + (f" Reason: {reason}" if reason else "")
                rows[Notification].append(Notification(recipient_id=student.id, application_id=application.id, message=message,
                                    created_at=when, read_at=when + timedelta(hours=5) if rnd.random() < 0.6 else None))
            when += timedelta(days=rnd.randint(1, 4), hours=rnd.randint(1, 8))
        application.updated_at = when

        if final == S.APPROVED and beds and rnd.random() < 0.9:
            rows[Placement].append(Placement(application_id=application.id, student_id=student.id, room_id=beds.pop().id,
                             start_date=min(when.date(), date.today())))
            counts["placements"] += 1

    for table_rows in rows.values():
        db.add_all(table_rows)
        db.flush()
    counts["beds"] = counts["placements"] + len(beds)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.seed", description=__doc__.split("\n\n")[0])
    parser.add_argument("--password", help="password for every mock account (default: a random one)")
    parser.add_argument("--clear", action="store_true", help="only remove the mock data")
    args = parser.parse_args()

    with SessionLocal() as db:
        clear(db)
        if not args.clear:
            counts = seed(db, args.password or secrets.token_urlsafe(16))
        db.commit()

    if args.clear:
        print("Mock data removed.")
    else:
        print(f"Added {counts['students']} students, {len(DORMITORIES)} dormitories with {counts['beds']} beds, "
              f"{counts['placements']} placements. Admin: admin@{DOMAIN}, students: studentNN@{DOMAIN}.")


if __name__ == "__main__":
    main()
