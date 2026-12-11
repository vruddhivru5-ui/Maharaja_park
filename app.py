
import os
import io
import csv
import re
import secrets
import sqlite3
from pathlib import Path
from datetime import datetime
from functools import wraps
import qrcode
from io import BytesIO
from flask import send_file

@app.route("/qr.png")
def generate_qr():
    website_url = os.getenv("PUBLIC_URL", "").strip()

    if not website_url.startswith("https://"):
        return "Please configure your public HTTPS website URL.", 400

    qr = qrcode.make(website_url)
    image_buffer = BytesIO()
    qr.save(image_buffer, format="PNG")
    image_buffer.seek(0)

    return send_file(
        image_buffer,
        mimetype="image/png",
        download_name="maharaja-park-qr.png"
    )

from dotenv import load_dotenv
load_dotenv()

import qrcode
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, jsonify, send_file, flash
)
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash


# ---------------- CONFIGURATION ----------------

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", DATA_DIR / "uploads"))

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "complaints.db"

app = Flask(__name__)
app.secret_key = os.getenv(
    "SECRET_KEY", "change-this-secret-before-deployment"
)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

PARK_NAME = "Maharaja Park"
PARK_LOCATION = "Maharaja Park, Hassan, Karnataka"

STATUSES = [
    "Registered",
    "In Progress",
    "Solved",
    "Rejected"
]

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}


def admin_emails():
    return {
        value.strip().lower()
        for value in os.getenv("ADMIN_EMAILS", "").split(",")
        if value.strip()
    }


def valid_email(email):
    return bool(re.fullmatch(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        email or ""
    ))


# ---------------- DATABASE ----------------

def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def current_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def initialize_database():
    with get_db() as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT UNIQUE,
                email TEXT,
                name TEXT DEFAULT '',
                password_hash TEXT,
                role TEXT DEFAULT 'user',
                created_at TEXT NOT NULL
            )
        """)

        # Add new authentication columns to an older database.
        existing_columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(users)").fetchall()
        }

        if "email" not in existing_columns:
            db.execute("ALTER TABLE users ADD COLUMN email TEXT")

        if "name" not in existing_columns:
            db.execute(
                "ALTER TABLE users ADD COLUMN name TEXT DEFAULT ''"
            )

        if "password_hash" not in existing_columns:
            db.execute(
                "ALTER TABLE users ADD COLUMN password_hash TEXT"
            )

        db.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email
            ON users(email COLLATE NOCASE)
            WHERE email IS NOT NULL
        """)

        db.executescript("""
            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_code TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                photo TEXT,
                status TEXT DEFAULT 'Registered',
                admin_note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS ratings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE NOT NULL,
                park_rating INTEGER NOT NULL,
                usefulness INTEGER NOT NULL,
                feedback TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
        """)


initialize_database()


# ---------------- USER SESSION ----------------

def current_user():
    user_id = session.get("user_id")

    if not user_id:
        return None

    with get_db() as db:
        return db.execute(
            "SELECT * FROM users WHERE id=?",
            (user_id,)
        ).fetchone()


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("home"))
        return function(*args, **kwargs)
    return wrapper


def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        user = current_user()

        if not user or user["role"] != "admin":
            return "Unauthorized access", 403

        return function(*args, **kwargs)
    return wrapper


# ---------------- HOME ----------------

@app.route("/")
def home():
    user = current_user()

    if user:
        if user["role"] == "admin":
            return redirect(url_for("admin_dashboard"))

        return redirect(url_for("dashboard"))

    return render_template(
        "index.html",
        park=PARK_NAME,
        location=PARK_LOCATION
    )


# ---------------- REGISTER ----------------

@app.route("/api/register", methods=["POST"])
def register():
    try:
        data = request.get_json(force=True)

        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""

        if len(name) < 2:
            raise ValueError("Please enter your full name.")

        if not valid_email(email):
            raise ValueError("Please enter a valid email address.")

        if len(password) < 8:
            raise ValueError(
                "Password must contain at least 8 characters."
            )

        role = "admin" if email in admin_emails() else "user"
        password_hash = generate_password_hash(password)

        with get_db() as db:
            existing = db.execute(
                "SELECT id FROM users WHERE email=? COLLATE NOCASE",
                (email,)
            ).fetchone()

            if existing:
                raise ValueError(
                    "This email is already registered. Please log in."
                )

            # phone is populated with email for compatibility with
            # older databases where phone was a required column.
            cursor = db.execute("""
                INSERT INTO users
                (phone, email, name, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                email,
                email,
                name,
                password_hash,
                role,
                current_time()
            ))

            user_id = cursor.lastrowid

        session.clear()
        session["user_id"] = user_id

        destination = (
            url_for("admin_dashboard")
            if role == "admin"
            else url_for("dashboard")
        )

        return jsonify({
            "success": True,
            "message": "Registration successful.",
            "role": role,
            "redirect": destination
        })

    except ValueError as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 400

    except sqlite3.IntegrityError:
        return jsonify({
            "success": False,
            "error": "This email is already registered."
        }), 400

    except Exception:
        app.logger.exception("Registration error")
        return jsonify({
            "success": False,
            "error": "Registration failed. Please try again."
        }), 500


# ---------------- LOGIN ----------------

@app.route("/api/login", methods=["POST"])
def login():
    try:
        data = request.get_json(force=True)

        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""

        if not valid_email(email) or not password:
            raise ValueError("Enter your email and password.")

        with get_db() as db:
            user = db.execute(
                "SELECT * FROM users WHERE email=? COLLATE NOCASE",
                (email,)
            ).fetchone()

            if not user or not user["password_hash"]:
                raise ValueError(
                    "Account not found. Please register first."
                )

            if not check_password_hash(
                user["password_hash"], password
            ):
                raise ValueError("Incorrect email or password.")

            # Admin privileges are controlled by the server's
            # ADMIN_EMAILS setting, not by the registration form.
            role = "admin" if email in admin_emails() else "user"

            db.execute(
                "UPDATE users SET role=? WHERE id=?",
                (role, user["id"])
            )

        session.clear()
        session["user_id"] = user["id"]

        destination = (
            url_for("admin_dashboard")
            if role == "admin"
            else url_for("dashboard")
        )

        return jsonify({
            "success": True,
            "role": role,
            "redirect": destination
        })

    except ValueError as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 400

    except Exception:
        app.logger.exception("Login error")
        return jsonify({
            "success": False,
            "error": "Login failed. Please try again."
        }), 500


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------------- USER DASHBOARD ----------------

@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()

    if user["role"] == "admin":
        return redirect(url_for("admin_dashboard"))

    with get_db() as db:
        complaints = db.execute("""
            SELECT * FROM complaints
            WHERE user_id=?
            ORDER BY id DESC
        """, (user["id"],)).fetchall()

    return render_template(
        "dashboard.html",
        user=user,
        complaints=complaints,
        total=len(complaints),
        park=PARK_NAME,
        location=PARK_LOCATION
    )


# ---------------- REGISTER COMPLAINT ----------------

@app.route("/complaint", methods=["POST"])
@login_required
def register_complaint():
    user = current_user()

    if user["role"] != "user":
        return redirect(url_for("admin_dashboard"))

    category = (request.form.get("category") or "").strip()
    description = (request.form.get("description") or "").strip()

    if not category or len(description) < 10:
        flash(
            "Please select a category and enter a description.",
            "error"
        )
        return redirect(url_for("dashboard"))

    photo = request.files.get("photo")
    photo_name = None

    if photo and photo.filename:
        extension = (
            photo.filename.rsplit(".", 1)[-1].lower()
            if "." in photo.filename else ""
        )

        if extension not in ALLOWED_EXTENSIONS:
            flash(
                "Only JPG, JPEG, PNG and WEBP photos are allowed.",
                "error"
            )
            return redirect(url_for("dashboard"))

        photo_name = secrets.token_hex(16) + "." + extension
        photo.save(UPLOAD_DIR / secure_filename(photo_name))

    created = current_time()

    with get_db() as db:
        cursor = db.execute("""
            INSERT INTO complaints (
                complaint_code, user_id, category,
                description, photo, status,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, 'Registered', ?, ?)
        """, (
            "TEMP",
            user["id"],
            category,
            description,
            photo_name,
            created,
            created
        ))

        complaint_id = cursor.lastrowid
        complaint_code = (
            f"MPH-{datetime.now():%y%m%d}-{complaint_id:05d}"
        )

        db.execute("""
            UPDATE complaints
            SET complaint_code=?
            WHERE id=?
        """, (complaint_code, complaint_id))

    flash(
        f"Complaint registered successfully. ID: {complaint_code}",
        "success"
    )

    return redirect(url_for("dashboard"))


# ---------------- COMPLAINT TRACKING ----------------

@app.route("/track")
@login_required
def track_complaint():
    code = (request.args.get("id") or "").strip().upper()
    user = current_user()

    with get_db() as db:
        if user["role"] == "admin":
            complaint = db.execute("""
                SELECT c.*, u.email
                FROM complaints c
                JOIN users u ON u.id=c.user_id
                WHERE c.complaint_code=?
            """, (code,)).fetchone()
        else:
            complaint = db.execute("""
                SELECT *
                FROM complaints
                WHERE complaint_code=? AND user_id=?
            """, (code, user["id"])).fetchone()

    if not complaint:
        return jsonify({
            "success": False,
            "error": "Complaint not found."
        }), 404

    result = dict(complaint)

    result["photo_url"] = (
        url_for("uploaded_photo", filename=complaint["photo"])
        if complaint["photo"] else None
    )

    return jsonify({
        "success": True,
        "complaint": result
    })


# ---------------- PHOTO ACCESS ----------------

@app.route("/uploads/<filename>")
@login_required
def uploaded_photo(filename):
    safe_name = secure_filename(filename)
    path = UPLOAD_DIR / safe_name

    if not path.is_file():
        return "Photo not found", 404

    return send_file(path)


# ---------------- USER RATING ----------------

@app.route("/rating", methods=["POST"])
@login_required
def submit_rating():
    user = current_user()

    if user["role"] != "user":
        return redirect(url_for("admin_dashboard"))

    try:
        park_rating = max(
            1, min(5, int(request.form["park_rating"]))
        )
        usefulness = max(
            1, min(5, int(request.form["usefulness"]))
        )
        feedback = (request.form.get("feedback") or "")[:1000]

        with get_db() as db:
            db.execute("""
                INSERT INTO ratings (
                    user_id, park_rating, usefulness,
                    feedback, created_at
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id)
                DO UPDATE SET
                    park_rating=excluded.park_rating,
                    usefulness=excluded.usefulness,
                    feedback=excluded.feedback,
                    created_at=excluded.created_at
            """, (
                user["id"],
                park_rating,
                usefulness,
                feedback,
                current_time()
            ))

        flash("Thank you for your feedback!", "success")

    except Exception:
        flash("Please enter valid ratings.", "error")

    return redirect(url_for("dashboard"))


# ---------------- ADMIN DASHBOARD ----------------

@app.route("/admin")
@login_required
@admin_required
def admin_dashboard():
    with get_db() as db:
        stats = {
            "users": db.execute(
                "SELECT COUNT(*) FROM users WHERE role='user'"
            ).fetchone()[0],

            "total": db.execute(
                "SELECT COUNT(*) FROM complaints"
            ).fetchone()[0],

            "today": db.execute("""
                SELECT COUNT(*) FROM complaints
                WHERE date(created_at)=date('now','localtime')
            """).fetchone()[0],

            "progress": db.execute("""
                SELECT COUNT(*) FROM complaints
                WHERE status='In Progress'
            """).fetchone()[0],

            "solved": db.execute("""
                SELECT COUNT(*) FROM complaints
                WHERE status='Solved'
            """).fetchone()[0],

            "registered": db.execute("""
                SELECT COUNT(*) FROM complaints
                WHERE status='Registered'
            """).fetchone()[0]
        }

        complaints = db.execute("""
            SELECT c.*, COALESCE(u.email, u.phone) AS email
            FROM complaints c
            JOIN users u ON u.id=c.user_id
            ORDER BY c.id DESC
        """).fetchall()

        users = db.execute("""
            SELECT
                u.id,
                COALESCE(u.email, u.phone) AS email,
                u.name,
                u.created_at,
                COUNT(c.id) AS complaint_count
            FROM users u
            LEFT JOIN complaints c ON c.user_id=u.id
            WHERE u.role='user'
            GROUP BY u.id
            ORDER BY u.id DESC
        """).fetchall()

        ratings = db.execute("""
            SELECT r.*, COALESCE(u.email, u.phone) AS email
            FROM ratings r
            JOIN users u ON u.id=r.user_id
            ORDER BY r.id DESC
        """).fetchall()

        averages = db.execute("""
            SELECT AVG(park_rating), AVG(usefulness)
            FROM ratings
        """).fetchone()

        categories = db.execute("""
            SELECT category, COUNT(*) AS total
            FROM complaints
            GROUP BY category
        """).fetchall()

        rejected = db.execute("""
            SELECT COUNT(*) FROM complaints
            WHERE status='Rejected'
        """).fetchone()[0]

    chart = {
        "statusLabels": STATUSES,
        "statusValues": [
            stats["registered"],
            stats["progress"],
            stats["solved"],
            rejected
        ],
        "categoryLabels": [c["category"] for c in categories],
        "categoryValues": [c["total"] for c in categories],
        "parkRating": round(averages[0] or 0, 2),
        "usefulness": round(averages[1] or 0, 2)
    }

    return render_template(
        "admin.html",
        user=current_user(),
        stats=stats,
        complaints=complaints,
        users=users,
        ratings=ratings,
        chart=chart,
        park=PARK_NAME,
        location=PARK_LOCATION
    )


# ---------------- ADMIN STATUS UPDATE ----------------

@app.route("/admin/update/<int:complaint_id>", methods=["POST"])
@login_required
@admin_required
def update_complaint(complaint_id):
    status = request.form.get("status")
    note = (request.form.get("admin_note") or "")[:1000]

    if status not in STATUSES:
        flash("Invalid complaint status.", "error")
        return redirect(url_for("admin_dashboard"))

    with get_db() as db:
        db.execute("""
            UPDATE complaints
            SET status=?, admin_note=?, updated_at=?
            WHERE id=?
        """, (
            status,
            note,
            current_time(),
            complaint_id
        ))

    flash("Complaint updated successfully.", "success")
    return redirect(url_for("admin_dashboard"))


# ---------------- CSV EXPORT ----------------

@app.route("/admin/export.csv")
@login_required
@admin_required
def export_csv():
    with get_db() as db:
        rows = db.execute("""
            SELECT
                c.complaint_code,
                COALESCE(u.email, u.phone) AS email,
                c.category,
                c.description,
                c.status,
                c.admin_note,
                c.created_at,
                c.updated_at
            FROM complaints c
            JOIN users u ON u.id=c.user_id
            ORDER BY c.id DESC
        """).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Complaint ID",
        "User Email",
        "Category",
        "Description",
        "Status",
        "Admin Note",
        "Created",
        "Updated"
    ])

    for row in rows:
        writer.writerow(tuple(row))

    file_data = io.BytesIO(
        output.getvalue().encode("utf-8-sig")
    )
    file_data.seek(0)

    return send_file(
        file_data,
        mimetype="text/csv",
        as_attachment=True,
        download_name="maharaja_park_complaints.csv"
    )


# ---------------- PUBLIC QR CODE ----------------

@app.route("/qr.png")
def generate_qr():
    website = os.getenv(
        "PUBLIC_URL",
        request.url_root.rstrip("/")
    )

    qr = qrcode.make(website)
    buffer = io.BytesIO()
    qr.save(buffer, format="PNG")
    buffer.seek(0)

    return send_file(buffer, mimetype="image/png")


# ---------------- HEALTH CHECK ----------------

@app.route("/health")
def health():
    return jsonify({
        "status": "running",
        "application": "Maharaja Park Complaint Portal"
    })


@app.errorhandler(413)
def file_too_large(error):
    return "Photo size must be below 8 MB.", 413


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", 5000)),
        debug=False
    )
