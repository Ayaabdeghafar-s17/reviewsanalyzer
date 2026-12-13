import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).with_name("database.db")

def connect_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def create_tables():
    with connect_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('student','admin')),
            email TEXT UNIQUE,
            password_hash TEXT,
            ssn TEXT UNIQUE,
            CHECK ((role='student' AND ssn IS NOT NULL) OR
                   (role='admin' AND ssn IS NULL AND password_hash IS NOT NULL))
        );
        CREATE TABLE IF NOT EXISTS services (
            service_id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_name TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            time_gated INTEGER NOT NULL DEFAULT 0,
            released INTEGER NOT NULL DEFAULT 1,
            available_from TEXT,
            available_until TEXT
        );
        CREATE TABLE IF NOT EXISTS reviews (
            review_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            service_id INTEGER NOT NULL,
            feedback TEXT,
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            sentiment TEXT CHECK(sentiment IN ('positive','negative','neutral')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(user_id),
            FOREIGN KEY(service_id) REFERENCES services(service_id),
            UNIQUE(user_id, service_id)
        );
        CREATE TABLE IF NOT EXISTS problems (
            problem_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            service_id INTEGER NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending','in progress','solved')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(user_id),
            FOREIGN KEY(service_id) REFERENCES services(service_id)
        );
        CREATE TABLE IF NOT EXISTS problem_reviews (
            problem_id INTEGER NOT NULL,
            review_id INTEGER NOT NULL,
            PRIMARY KEY(problem_id, review_id),
            FOREIGN KEY(problem_id) REFERENCES problems(problem_id) ON DELETE CASCADE,
            FOREIGN KEY(review_id) REFERENCES reviews(review_id) ON DELETE CASCADE
        );
        """)
        # Safe migrations for databases created from the earlier supplied schema.
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(services)")}
        for name, declaration in (
            ("time_gated", "INTEGER NOT NULL DEFAULT 0"),
            ("released", "INTEGER NOT NULL DEFAULT 1"),
            ("available_from", "TEXT"),
            ("available_until", "TEXT"),
        ):
            if name not in cols:
                conn.execute(f"ALTER TABLE services ADD COLUMN {name} {declaration}")

def insert_students():
    students = [
        ("30700000000008", "Ahmed Ali", "ahmed@gmail.com"),
        ("30700000000007", "Omar Gamil", "omar@gmail.com"),
        ("30700000000006", "Sara Mohammed", "sara@gmail.com"),
        ("30700000000005", "Doha Anwar", "doha@gmail.com"),
        ("30700000000004", "Zahra Hassan", "zahra@gmail.com"),
        ("30700000000003", "Abdullah Ali", "abdullah@gmail.com"),
        ("30700000000002", "Youmna Salem", "youmna@gmail.com"),
        ("30700000000001", "Bassel Zohairy", "bassel@gmail.com"),
        ("30700000000009", "Salma Amer", "salma@gmail.com"),
        ("30700000000000", "Ibrahim Adel", "ibrahim@gmail.com"),
    ]
    with connect_db() as conn:
        conn.executemany("INSERT OR IGNORE INTO users(ssn,name,email,role) VALUES(?,?,?,'student')", students)

def insert_services():
    rows = [
        ("Library", "Library facilities and available resources.", 1, 0, 1),
        ("Wi-Fi", "Internet connectivity and network services.", 1, 0, 1),
        ("Student Affairs", "Student records and administrative assistance.", 1, 0, 1),
        ("Classrooms", "Classroom facilities and learning environment.", 1, 0, 1),
        ("Laboratories", "Laboratory facilities and equipment.", 1, 0, 1),
        ("Course Books & Materials", "Availability of course materials.", 1, 1, 1),
        ("Assignments", "Assignment submission services.", 1, 1, 0),
        ("Quizzes", "Online quizzes and assessments.", 1, 1, 0),
        ("Midterm Exams", "Midterm examination arrangements.", 1, 1, 0),
    ]
    with connect_db() as conn:
        conn.executemany("""INSERT OR IGNORE INTO services
            (service_name,description,is_active,time_gated,released) VALUES(?,?,?,?,?)""", rows)

def check_student(ssn):
    with connect_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE ssn=? AND role='student'", (ssn,)).fetchone()
        return dict(row) if row else None

def create_student_password(ssn, email, password_hash):
    with connect_db() as conn:
        cur = conn.execute("""UPDATE users SET password_hash=?
            WHERE ssn=? AND role='student' AND lower(email)=lower(?) AND password_hash IS NULL""",
            (password_hash, ssn, email))
        return cur.rowcount == 1

def get_user_by_email(email, role):
    with connect_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE (lower(email)=lower(?) OR name=?) AND role=?",
                           (email, email, role)).fetchone()
        return dict(row) if row else None

def ensure_default_admin(password_hash):
    with connect_db() as conn:
        row = conn.execute("SELECT user_id FROM users WHERE role='admin' LIMIT 1").fetchone()
        if row is None:
            conn.execute("INSERT INTO users(name,role,email,password_hash) VALUES(?,?,?,?)",
                         ("Administrator", "admin", "admin123", password_hash))

def select_service(active_only=False):
    with connect_db() as conn:
        sql = "SELECT * FROM services"
        if active_only:
            sql += " WHERE is_active=1"
        return [dict(r) for r in conn.execute(sql)]

def select_reviews():
    with connect_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM reviews ORDER BY created_at DESC, review_id DESC")]

def select_problem():
    with connect_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM problems ORDER BY created_at DESC")]

def select_user(ssn):
    with connect_db() as conn:
        r = conn.execute("SELECT user_id,name FROM users WHERE ssn=? AND role='student'", (ssn,)).fetchone()
        return tuple(r) if r else None

def analyze_sentiment(rating):
    if not isinstance(rating, int) or not 1 <= rating <= 5:
        raise ValueError("Rating must be an integer from 1 to 5.")
    return "negative" if rating <= 2 else "neutral" if rating == 3 else "positive"

def submit_review(user_id, service_id, rating, feedback=None):
    sentiment = analyze_sentiment(rating)
    with connect_db() as conn:
        conn.execute("""INSERT INTO reviews(user_id,service_id,rating,feedback,sentiment)
            VALUES(?,?,?,?,?) ON CONFLICT(user_id,service_id) DO UPDATE SET
            rating=excluded.rating, feedback=excluded.feedback, sentiment=excluded.sentiment,
            created_at=CURRENT_TIMESTAMP""", (user_id, service_id, rating, feedback, sentiment))

def insert_problem(user_id, service_id, description):
    with connect_db() as conn:
        conn.execute("INSERT INTO problems(user_id,service_id,description) VALUES(?,?,?)",
                     (user_id, service_id, description))

def update_problem_status(problem_id, new_status):
    with connect_db() as conn:
        cur = conn.execute("UPDATE problems SET status=? WHERE problem_id=?", (new_status, problem_id))
        return cur.rowcount == 1

def delete_review(review_id, user_id):
    with connect_db() as conn:
        conn.execute("DELETE FROM problem_reviews WHERE review_id=?", (review_id,))
        cur = conn.execute("DELETE FROM reviews WHERE review_id=? AND user_id=?", (review_id, user_id))
        return cur.rowcount == 1

def insert_services(rows=None):
    if rows is None:
        rows = [
            ("Library", "Library facilities and available resources.", 1),
            ("Wi-Fi", "Internet connectivity and network services.", 1),
            ("Student Affairs", "Student records and administrative assistance.", 1),
            ("Classrooms", "Classroom facilities and learning environment.", 1),
            ("Laboratories", "Laboratory facilities and equipment.", 1),
            ("Course Books & Materials", "Availability of course materials.", 1),
            ("Assignments", "Assignment submission services.", 1),
            ("Quizzes", "Online quizzes and assessments.", 1),
            ("Midterm Exams", "Midterm examination arrangements.", 1),
        ]
    with connect_db() as conn:
        conn.executemany("INSERT OR IGNORE INTO services(service_name,description,is_active) VALUES(?,?,?)", rows)

def update_service_status(service_id, flag):
    with connect_db() as conn:
        cur = conn.execute("UPDATE services SET is_active=? WHERE service_id=?", (flag, service_id))
        return cur.rowcount == 1

def update_service_release(service_id, released):
    with connect_db() as conn:
        cur = conn.execute("UPDATE services SET released=? WHERE service_id=?", (int(bool(released)), service_id))
        return cur.rowcount == 1

def add_service_full(name, description, active, gated, released, start=None, end=None):
    with connect_db() as conn:
        conn.execute("""INSERT INTO services(service_name,description,is_active,time_gated,released,available_from,available_until)
            VALUES(?,?,?,?,?,?,?)""", (name, description, int(active), int(gated), int(released), start, end))

def update_service_full(service_id, active=None, released=None):
    with connect_db() as conn:
        if active is not None:
            conn.execute("UPDATE services SET is_active=? WHERE service_id=?", (int(active), service_id))
        if released is not None:
            conn.execute("UPDATE services SET released=? WHERE service_id=?", (int(released), service_id))

def delete_service(service_id):
    with connect_db() as conn:
        conn.execute("DELETE FROM problem_reviews WHERE problem_id IN (SELECT problem_id FROM problems WHERE service_id=?)", (service_id,))
        conn.execute("DELETE FROM problems WHERE service_id=?", (service_id,))
        conn.execute("DELETE FROM problem_reviews WHERE review_id IN (SELECT review_id FROM reviews WHERE service_id=?)", (service_id,))
        conn.execute("DELETE FROM reviews WHERE service_id=?", (service_id,))
        cur = conn.execute("DELETE FROM services WHERE service_id=?", (service_id,))
        return cur.rowcount == 1

def get_services():
    return select_service(active_only=True)

def update_review(review_id, new_rating, new_feedback=None):
    sentiment = analyze_sentiment(new_rating)
    with connect_db() as conn:
        conn.execute("UPDATE reviews SET rating=?,feedback=?,sentiment=? WHERE review_id=?",
                     (new_rating,new_feedback,sentiment,review_id))

def insert_review(user_id, service_id, rating, feedback=None):
    submit_review(user_id, service_id, rating, feedback)

def insert_admin(name, password_hash):
    with connect_db() as conn:
        conn.execute("INSERT INTO users(name,role,email,password_hash) VALUES(?,?,?,?)",
                     (name,"admin",name,password_hash))
