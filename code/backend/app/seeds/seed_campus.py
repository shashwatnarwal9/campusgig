"""Fill the local development database with realistic-looking campus activity.

Run from ``backend`` with ``python -m app.seeds.seed_campus``. Every person here is
invented. The password for new accounts comes from SEED_PASSWORD, or a secure
prompt. Like seed_gigs, it refuses any database but the local dev one, and reruns
only add what is missing.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from getpass import getpass

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.application import Application, ApplicationStatus
from app.models.gig import Gig, GigCategory
from app.models.user import User
from app.schemas.auth import RegisterRequest
from app.seeds.seed_gigs import _assert_local_development_database
from app.services import application_service, auth_service, ledger_service

C = GigCategory

# key: (email, roll_no, dept, batch, bio)
STUDENTS = {
    "aarav": ("amehta_be23@thapar.edu", "102303114", "Computer Engineering", 2027,
              "Third-year COE. I build React and FastAPI apps and have shipped two club websites. "
              "Free most evenings after 6 and on weekends."),
    "ishita": ("ikapoor_be24@thapar.edu", "102403027", "Computer Science & Business Systems", 2028,
               "Design-first developer. Figma, Tailwind and a lot of opinions about spacing. "
               "Happy to do quick UI fixes between classes."),
    "rohan": ("rgill_be22@thapar.edu", "102203488", "Electronics & Communication", 2026,
              "Final-year ECE. Arduino, ESP32 and PCB layout in KiCad. I've mentored juniors in "
              "the robotics society for two years."),
    "simran": ("ssandhu_be23@thapar.edu", "102316052", "Biotechnology", 2027,
               "Biotech student who writes. Lab reports, research summaries and content for "
               "society newsletters. Careful with citations."),
    "kabir": ("kbatra_be25@thapar.edu", "102503201", "Computer Engineering", 2029,
              "First-year, learning fast. Python, a bit of C++, and I'm good with Excel. "
              "Looking for small gigs to build a track record."),
    "ananya": ("asharma_be22@thapar.edu", "102215067", "Mathematics & Computing", 2026,
               "Final-year MnC. I tutor discrete maths, probability and DSA. 40+ hours of peer "
               "tutoring, mostly first and second years."),
    "dev": ("dchopra_be23@thapar.edu", "102308145", "Mechanical Engineering", 2027,
            "Mech student with a camera. Event photography, product shots and short reels. "
            "Own a Sony a6400 with two lenses."),
    "meher": ("mgrewal_be24@thapar.edu", "102411033", "Civil Engineering", 2028,
              "Civil, AutoCAD and Revit. I also make clean presentation decks and posters "
              "when deadlines pile up."),
    "arjun": ("asingh_be22@thapar.edu", "102206091", "Electrical Engineering", 2026,
              "Electrical, MATLAB and Simulink. Can help with control systems labs and "
              "explaining circuits without the jargon."),
    "tanvi": ("tbansal_be23@thapar.edu", "102303377", "Computer Engineering", 2027,
              "Android and Flutter dev, two apps on the Play Store. Also run events for the "
              "coding society, so I know how fests actually get organised."),
    "nikhil": ("nverma_be24@thapar.edu", "102409118", "Chemical Engineering", 2028,
               "Chemical engineering, data on the side. Pandas, Power BI and dashboards for "
               "society finances."),
    "riya": ("rjain_be25@thapar.edu", "102516064", "Biotechnology", 2029,
             "Fresher who loves illustration. Procreate and Canva, quick turnaround on "
             "stickers, posters and Instagram posts."),
}

# Arham signs up through the app; the seed only gives him gigs if his account exists.
ARHAM_EMAIL = "marham_be24@thapar.edu"

# (poster, title, category, budget_rs, deadline_days, duration_days, description)
GIGS = [
    ("arham", "React dashboard for hostel mess feedback", C.DEVELOPMENT, 5000, 12, 4,
     "Our hostel mess committee collects feedback on paper. I want a small React page where "
     "students rate each meal (1-5) with an optional comment, and a dashboard showing weekly "
     "averages per meal. Firebase or a simple FastAPI backend is fine. Should work on phones."),
    ("arham", "Tutor me through DBMS normalisation and SQL joins", C.TUTORING, 1000, 6, 2,
     "MST is next week and I keep mixing up 2NF, 3NF and BCNF. Looking for two one-hour sessions "
     "with worked examples, plus practice on inner, outer and self joins in MySQL."),
    ("arham", "Logo and poster for our department tech talk", C.DESIGN, 1800, 9, 2,
     "DCSE is hosting an alumni talk on getting into backend engineering. Need a simple logo "
     "mark for the series and one A3 poster plus an Instagram square. Source files required."),
    ("arham", "Photographer for the DCSE farewell evening", C.PHOTOGRAPHY, 3000, 20, 1,
     "Farewell for the final years, 6 to 9 pm in the auditorium. Need candids, group photos of "
     "each section and stage shots. Edited JPEGs in a Drive folder within four days."),
    ("arham", "Proofread my summer internship report", C.WRITING, 800, 5, 1,
     "Eighteen-page report on a web scraping project from my internship. Grammar, flow and "
     "consistent formatting only, the technical content stays as is. Word file, track changes."),

    ("tanvi", "Landing page for our coding society's hackathon", C.DEVELOPMENT, 6000, 14, 5,
     "We need a one-page site for a 24-hour hackathon: schedule, tracks, FAQ, sponsor logos and "
     "a registration link to a Google Form. Must look good on phones. React or plain HTML both "
     "fine, and we'll host it on Netlify. Content is ready in a doc."),
    ("rohan", "Design a PCB for a line-follower robot", C.DEVELOPMENT, 4500, 20, 6,
     "Schematic is done; need a two-layer board layout in KiCad for an ATmega328 line follower "
     "with five IR sensors and an L298N driver. Deliver Gerbers ready for JLCPCB and a short note "
     "on component placement."),
    ("simran", "Proofread and format a 30-page project report", C.WRITING, 1800, 6, 2,
     "Final-year style biotech project report on enzyme kinetics. Need grammar and flow fixes, "
     "consistent headings, figure numbering and APA references. Word file, track changes on "
     "please. No rewriting of results."),
    ("kabir", "Weekend tutoring for Data Structures (2 sessions)", C.TUTORING, 1200, 9, 2,
     "Struggling with trees, heaps and graph traversal before the MST. Looking for two 90-minute "
     "sessions in the library this weekend, with practice problems. C++ preferred."),
    ("ananya", "Make 10 slides explaining Bayes' theorem for juniors", C.ACADEMIC_HELP, 900, 7, 2,
     "I'm running a revision session for second years. Need a clean, visual deck (Google Slides) "
     "with two worked examples and one diagram. I'll provide the content outline."),
    ("dev", "Second shooter for the cultural night", C.PHOTOGRAPHY, 3500, 12, 1,
     "Need a second photographer from 6 to 10 pm at the open-air theatre. Candids of the crowd "
     "and backstage while I cover the stage. Bring your own camera; deliver lightly edited "
     "JPEGs within three days."),
    ("meher", "AutoCAD floor plan for a hostel common room redesign", C.DESIGN, 2500, 15, 4,
     "Our hostel council is proposing a common-room makeover. I have hand sketches and "
     "measurements; need a proper 2D floor plan with furniture layout and one 3D view."),
    ("nikhil", "Power BI dashboard for a society's yearly expenses", C.OTHER, 3000, 18, 4,
     "Have an Excel sheet of about 400 expense rows across events. Need a dashboard showing spend "
     "by event, month and category, plus a one-page PDF export for the faculty advisor."),
    ("riya", "Illustrated sticker set for the freshers' welcome kit", C.DESIGN, 2000, 10, 3,
     "Eight cute campus-themed stickers (library, canteen chai, cycles, hostel life). Print-ready "
     "PNG at 300 dpi with cut lines. I can share references and the colour palette."),
    ("aarav", "Fix login and deploy a Flask app to Render", C.DEVELOPMENT, 2200, 5, 2,
     "Small attendance app for our lab. Session login breaks after deploy and static files 404. "
     "Need it working on Render with a Postgres add-on and a short README of what you changed."),
    ("ishita", "Write Instagram captions for a month of club posts", C.WRITING, 1500, 11, 3,
     "Twelve posts already designed for the design club. Need short, warm captions with a call to "
     "action and relevant hashtags. Tone: friendly, not cringe."),
    ("arjun", "Help with a Simulink model for a DC motor speed controller", C.ACADEMIC_HELP,
     1600, 8, 3, "Lab assignment: PID speed control of a DC motor. My model runs but the response "
     "oscillates. Want someone to walk me through tuning and explain why, not just send a file."),
    ("tanvi", "Volunteer coordinator for the hackathon (2 days)", C.EVENTS, 2800, 14, 2,
     "Manage 15 volunteers across registration, food and help desk for two days. Make the rota, "
     "run a short briefing and be the point of contact on the day."),
    ("simran", "Record and edit a 3-minute explainer video", C.PHOTOGRAPHY, 4000, 16, 4,
     "Short video explaining our lab's water-testing project for an outreach competition. Simple "
     "screen-and-voice style with captions and background music. Script is ready."),
    ("kabir", "Clean up and analyse a Google Forms survey in Python", C.ACADEMIC_HELP, 1400, 10, 2,
     "About 250 responses on mess food satisfaction. Need cleaning, a few charts and a "
     "Jupyter notebook I can learn from."),
    ("meher", "Poster series for a sustainability week", C.DESIGN, 2200, 13, 3,
     "Five A3 posters on water, energy, waste, cycling and food. Consistent style, minimal "
     "text, one QR code each. Editable source files required."),
]

# (gig title, applicant, message, bid_rs or None)
APPLICATIONS = [
    ("React dashboard for hostel mess feedback", "aarav",
     "I've built two FastAPI + React apps for clubs. I'd use Chart.js for the weekly averages and "
     "can have a first version in three days.", None),
    ("React dashboard for hostel mess feedback", "tanvi",
     "Firebase would keep this cheap to host. I'll make it a PWA so students can add it to their "
     "home screen.", 5500),
    ("React dashboard for hostel mess feedback", "kabir",
     "Still early in React but I've done the Excel side of mess feedback before, so I know what "
     "the committee wants to see.", 4000),
    ("Tutor me through DBMS normalisation and SQL joins", "ananya",
     "I'll bring a sheet of past MST questions. First session normal forms, second one joins on a "
     "sample schema.", None),
    ("Tutor me through DBMS normalisation and SQL joins", "nikhil",
     "Use SQL daily for dashboards. Happy to do both sessions in the library this weekend.", 800),
    ("Logo and poster for our department tech talk", "riya",
     "I'll share three logo directions by tomorrow evening, then build the poster around the one "
     "you pick.", 1500),
    ("Logo and poster for our department tech talk", "ishita",
     "Designed posters for the design club's talks. Will deliver Figma source and print-ready "
     "PDF.", None),
    ("Logo and poster for our department tech talk", "meher",
     "Clean, minimal layouts are my thing. Can do it in two days.", None),
    ("Photographer for the DCSE farewell evening", "dev",
     "Covered three fests this year. I'll bring a flash for the group shots indoors.", None),
    ("Photographer for the DCSE farewell evening", "riya",
     "Comfortable in low light and quick with edits. Can share my portfolio.", 2600),
    ("Proofread my summer internship report", "simran",
     "I proofread reports for my batch every semester. Turnaround in a day.", 700),
    ("Proofread my summer internship report", "arjun",
     "Wrote and formatted my own internship report last year, so I know what faculty look for.",
     None),

    ("Landing page for our coding society's hackathon", "aarav",
     "Built the robotics club site last semester in React. Can share the link and finish in four "
     "days.", None),
    ("Landing page for our coding society's hackathon", "ishita",
     "I'd design it in Figma first so you can approve the look, then build it. Mobile-first.",
     6500),
    ("Design a PCB for a line-follower robot", "arjun",
     "Done two-layer boards in KiCad for my minor project. Can turn this around in five days.",
     None),
    ("Proofread and format a 30-page project report", "ananya",
     "I edit reports for my batch often and I'm strict about reference formatting.", 1500),
    ("Weekend tutoring for Data Structures (2 sessions)", "ananya",
     "I tutor DSA regularly. We'll do heaps on Saturday and graphs on Sunday with past questions.",
     None),
    ("Weekend tutoring for Data Structures (2 sessions)", "aarav",
     "Free both days after lunch. I like explaining with dry runs on paper.", 1000),
    ("Second shooter for the cultural night", "riya",
     "I shoot on a Canon 200D and I'm comfortable in low light. Would love the experience.", 3000),
    ("AutoCAD floor plan for a hostel common room redesign", "dev",
     "I use AutoCAD and SketchUp for my design projects and can add the 3D view.", None),
    ("Power BI dashboard for a society's yearly expenses", "kabir",
     "I've made Excel dashboards for my hostel mess committee and I'm picking up Power BI now.",
     2500),
    ("Illustrated sticker set for the freshers' welcome kit", "ishita",
     "Love this brief. I'll send two rough sketches before going to final art.", None),
    ("Fix login and deploy a Flask app to Render", "tanvi",
     "Sounds like a SECRET_KEY or session cookie issue plus static path config. Can fix today.",
     None),
    ("Write Instagram captions for a month of club posts", "simran",
     "I write the newsletter for our society. Happy to send three sample captions first.", None),
    ("Help with a Simulink model for a DC motor speed controller", "rohan",
     "Did the same lab last year. We can tune it together over a call and I'll explain each "
     "gain.", 1400),
    ("Record and edit a 3-minute explainer video", "dev",
     "I edit reels in Premiere Pro. Can record the voiceover in the media lab.", None),
    ("Clean up and analyse a Google Forms survey in Python", "nikhil",
     "I'll keep the notebook commented so you can follow along. Two days is plenty.", None),
]

# Gigs whose first listed applicant is awarded, so there are live contracts too.
AWARDED = ("Design a PCB for a line-follower robot", "Fix login and deploy a Flask app to Render")

WALLET_TOPUP_PAISE = 20_000_00  # simulated Rs 20,000 per new account


def seed() -> None:
    _assert_local_development_database()
    now = datetime.now(UTC)
    with SessionLocal() as db:
        users: dict[str, User] = {}
        missing = [k for k, s in STUDENTS.items()
                   if db.scalar(select(User).where(User.email == s[0])) is None]
        password = None
        if missing:
            password = os.environ.get("SEED_PASSWORD") or getpass("Password for new accounts: ")
        for key, (email, roll_no, dept, batch, bio) in STUDENTS.items():
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                user = auth_service.register(db, RegisterRequest(
                    email=email, password=password, roll_no=roll_no, dept=dept, batch=batch))
                user.bio = bio
                ledger_service.deposit(db, user, WALLET_TOPUP_PAISE)
                db.commit()
            users[key] = user
        arham = db.scalar(select(User).where(User.email == ARHAM_EMAIL))
        if arham is not None:
            users["arham"] = arham

        gigs: dict[str, Gig] = {}
        new_gigs = 0
        for poster, title, category, budget, deadline_days, duration, description in GIGS:
            if poster not in users:
                continue
            gig = db.scalar(select(Gig).where(Gig.title == title))
            if gig is None:
                gig = Gig(poster_id=users[poster].id, title=title, description=description,
                          category=category, budget=budget,
                          deadline=now + timedelta(days=deadline_days), duration_days=duration)
                db.add(gig)
                new_gigs += 1
            gigs[title] = gig
        db.commit()

        new_apps = 0
        for title, applicant, message, bid in APPLICATIONS:
            gig = gigs.get(title)
            if gig is None:
                continue
            exists = db.scalar(select(Application).where(
                Application.gig_id == gig.id, Application.applicant_id == users[applicant].id))
            if exists is None and gig.state.value == "OPEN":
                application_service.apply_to_gig(
                    db, gig.id, users[applicant], message, bid * 100 if bid else None)
                new_apps += 1

        awarded = 0
        for title in AWARDED:
            gig = gigs[title]
            first = next(a for t, a, _, _ in APPLICATIONS if t == title)
            app = db.scalar(select(Application).where(
                Application.gig_id == gig.id, Application.applicant_id == users[first].id))
            if app is not None and app.status is ApplicationStatus.APPLIED:
                application_service.set_status(
                    db, app.id, db.get(User, gig.poster_id), ApplicationStatus.ACCEPTED)
                awarded += 1

    print(f"Campus seed: {len(missing)} accounts, {new_gigs} gigs, {new_apps} applications, "
          f"{awarded} contracts added.")
    for email, *_ in STUDENTS.values():
        print(f"  {email}")


if __name__ == "__main__":
    seed()
