import os
import re
import sqlite3
from flask_login import UserMixin
import secrets
from datetime import datetime, date
from sqlalchemy.orm import synonym
from flask_login import login_required, current_user
from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, g, jsonify
)
from scoring_service import calculate_weighted_score
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from jinja2 import TemplateNotFound
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from sqlalchemy import text

import smtplib
from email.message import EmailMessage
import os, smtplib, ssl, secrets

from flask_mail import Mail, Message
mail = Mail()
from functools import wraps
from sqlalchemy import func



def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if (current_user.role or "").lower() not in [r.lower() for r in roles]:
                flash("Access denied.", "error")
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapped
    return decorator


from flask import redirect, url_for, flash, request
from flask_login import current_user

def require_login():
    if not current_user.is_authenticated:
        flash("Please login first.", "error")
        return redirect(url_for("login"))
    return None

def require_role(*roles):
    auth = require_login()
    if auth:
        return auth
    if current_user.role not in roles:
        flash("Access denied.", "error")
        return redirect(url_for(home_for_role(current_user.role)))
    return None


def send_email(to_email: str, subject: str, body: str):
    username = os.environ.get("MAIL_USERNAME")
    password = os.environ.get("MAIL_PASSWORD")
    sender = os.environ.get("MAIL_DEFAULT_SENDER", username)

    if not username or not password:
        raise RuntimeError("Missing MAIL_USERNAME or MAIL_PASSWORD env vars")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as smtp:
        smtp.login(username, password)
        smtp.send_message(msg)


# ---------------------------
# DB Auto-migration (SQLite)
# Fix: "no such column: users.specialization" etc.
# ---------------------------import sqlite3  # make sure this exists at the top of app.py

def _sqlite_has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    """
    Returns True if `column` exists in `table` (SQLite).
    """
    cur = conn.execute(f"PRAGMA table_info({table})")
    cols = [row[1] for row in cur.fetchall()]  # row[1] = column name
    return column in cols


def _sqlite_add_column(conn: sqlite3.Connection, table: str, coldef: str):
    """
    Adds a column in SQLite using:
    ALTER TABLE <table> ADD COLUMN <coldef>

    coldef example: "specialization VARCHAR(100)"
    """
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {coldef}")


def ensure_sqlite_columns():
    # Only for sqlite files
    if not os.path.exists(db_path):
        return

    conn = sqlite3.connect(db_path)
    try:
        # users.specialization
        if not _sqlite_has_column(conn, "users", "specialization"):
            _sqlite_add_column(conn, "users", "specialization VARCHAR(100)")

        # projects.is_template
        if not _sqlite_has_column(conn, "projects", "is_template"):
            _sqlite_add_column(conn, "projects", "is_template BOOLEAN DEFAULT 0")

        # projects.judge_accept_token
        if not _sqlite_has_column(conn, "projects", "judge_accept_token"):
            _sqlite_add_column(conn, "projects", "judge_accept_token VARCHAR(100)")

        # projects.judge_accepted
        if not _sqlite_has_column(conn, "projects", "judge_accepted"):
            _sqlite_add_column(conn, "projects", "judge_accepted BOOLEAN DEFAULT 0")

        # projects.submission_filename
        if not _sqlite_has_column(conn, "projects", "submission_filename"):
            _sqlite_add_column(conn, "projects", "submission_filename VARCHAR(255)")

        if not _sqlite_has_column(conn, "projects", "submission_filename"):
            _sqlite_add_column(conn, "projects", "submission_filename TEXT")

        if not _sqlite_has_column(conn, "projects", "submission_original_name"):
            _sqlite_add_column(conn, "projects", "submission_original_name TEXT")

        if not _sqlite_has_column(conn, "projects", "judge_status"):
            _sqlite_add_column(conn, "projects", "judge_status TEXT")

        # Only if you're using pending id:
        if not _sqlite_has_column(conn, "projects", "judge_pending_id"):
            _sqlite_add_column(conn, "projects", "judge_pending_id INTEGER")


        conn.commit()
    finally:
        conn.close()

# ---------------------------
# App + DB config
# ---------------------------
app = Flask(__name__)

from flask import g
from flask_login import current_user

@app.before_request
def sync_g_user():
    g.user = current_user if current_user.is_authenticated else None

app.config["SECRET_KEY"] = "change-this-to-a-fixed-secret"  # IMPORTANT: must be constant

login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.init_app(app)
app.config["SECRET_KEY"] = "any-strong-secret"  # TODO: change later
app.config["SECRET_KEY"] = "a-fixed-secret-key"

os.makedirs(app.instance_path, exist_ok=True)
db_path = os.path.join(app.instance_path, "smarteval.db")
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["MAIL_SERVER"] = os.getenv("MAIL_SERVER", "smtp.gmail.com")
app.config["MAIL_PORT"] = int(os.getenv("MAIL_PORT", "587"))
app.config["MAIL_USE_TLS"] = os.getenv("MAIL_USE_TLS", "1") == "1"
app.config["MAIL_USE_SSL"] = os.getenv("MAIL_USE_SSL", "0") == "1"
app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD")
app.config["MAIL_DEFAULT_SENDER"] = os.getenv("MAIL_DEFAULT_SENDER", app.config["MAIL_USERNAME"])

mail.init_app(app)

def send_reviewer_assignment_email(to_email: str, accept_url: str, project_name: str):
    msg = Message(
        subject=f"SmartEval: Review request for '{project_name}'",
        recipients=[to_email],
    )
    msg.body = (
        f"You have been invited to review the project '{project_name}'.\n\n"
        f"Accept: {accept_url}\n\n"
        f"If you did not expect this email, ignore it."
    )
    mail.send(msg)
# Uploads
UPLOAD_FOLDER = os.path.join(app.instance_path, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB

db = SQLAlchemy(app)

app.config["MAIL_SERVER"] = os.getenv("MAIL_SERVER", "smtp.gmail.com")
app.config["MAIL_PORT"] = int(os.getenv("MAIL_PORT", "587"))
app.config["MAIL_USE_TLS"] = True
app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME")   # sender email
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD")   # app password
app.config["MAIL_SENDER"] = os.getenv("MAIL_SENDER", app.config["MAIL_USERNAME"])

# ---------------------------
# Constants
# ---------------------------
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
ALLOWED_ROLES = {"student", "judge", "reviewer", "admin", "organizer"}

# Same list used in Register + Project
SPECIALIZATIONS = [
    "AI",
    "Cyber Security",
    "Data Science",
    "Software Engineering",
    "Networks",
    "Cloud Computing",
    "Mobile Development",
    "Web Development",
    "Embedded Systems",
    "Robotics",
]

ALLOWED_EXTENSIONS = {"pdf", "zip", "rar", "7z", "docx"}  # change if needed


# ---------------------------
# Models
# ---------------------------
from flask_login import UserMixin

class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), nullable=False, default="student")
    specialization = db.Column(db.String(100), nullable=True)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

from flask import g

@app.before_request
def sync_g_user():
    g.user = current_user if current_user.is_authenticated else None

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class Event(db.Model):
    __tablename__ = 'events'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    date = db.Column(db.DateTime, nullable=False)
    tracks = db.Column(db.String(255), nullable=True)
    description = db.Column(db.Text, nullable=True)


class Project(db.Model):
    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)

    # Basic info
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(80), nullable=True)
    specialization = db.Column(db.String(80), nullable=True)

    team_members = db.Column(db.Text, nullable=True)
    contact_email = db.Column(db.String(255), nullable=True)

    # Submission file (optional but recommended if you upload PDFs)
    submission_filename = db.Column(db.String(255), nullable=True)         # stored filename on server
    submission_original_name = db.Column(db.String(255), nullable=True)    # original uploaded filename

    # Scoring / status
    average_score = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(30), nullable=False, default="Pending")   # e.g. Pending/Assigned/Graded
    feedback = db.Column(db.Text, nullable=True)
    is_published = db.Column(db.Boolean, nullable=False, default=False)

    # Event & owner
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    # Template projects (if you use templates)
    is_template = db.Column(db.Boolean, nullable=False, default=False)

    # --- Reviewer assignment flow (DB uses judge_* names) ---
    judge_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)          # accepted reviewer
    judge_pending_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)  # invited reviewer (pending)
    judge_accept_token = db.Column(db.String(100), nullable=True)                        # token for accept link
    judge_status = db.Column(db.String(20), nullable=False, default="none")              # none/pending/accepted/rejected

    # --- Aliases: let the app use reviewer_* while DB stays judge_* ---
    reviewer_id = db.synonym("judge_id")
    reviewer_pending_id = db.synonym("judge_pending_id")
    reviewer_accept_token = db.synonym("judge_accept_token")
    reviewer_status = db.synonym("judge_status")

    innovation_score = db.Column(db.Integer, default=None)
    clarity_score = db.Column(db.Integer, default=None)
    completeness_score = db.Column(db.Integer, default=None)
    feedback = db.Column(db.Text, default=None)

    def __repr__(self):
        return f"<Project id={self.id} name={self.name!r} event_id={self.event_id} student_id={self.student_id}>"




class Evaluation(db.Model):
    __tablename__ = "evaluations"

    id = db.Column(db.Integer, primary_key=True)

    # DB uses judge_id (keep it)
    judge_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False)

    innovation = db.Column(db.Integer, nullable=False)
    clarity = db.Column(db.Integer, nullable=False)
    completeness = db.Column(db.Integer, nullable=False)

    # ✅ use feedback (because your code sends feedback=...)
    feedback = db.Column(db.String(500))

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # ✅ total score column
    total_score = db.Column(db.Float, default=0.0)
    # ✅ aliases (optional but very helpful)
    reviewer_id = synonym("judge_id")
    score = synonym("total_score")   # so score=... also works
    comments = synonym("feedback")   # if templates still use comments


# ---------------------------
# Email sending
# ---------------------------
def send_email(to_email: str, subject: str, body: str):
    smtp_user = os.environ.get("MAIL_USERNAME")
    smtp_pass = os.environ.get("MAIL_PASSWORD")
    sender = os.environ.get("MAIL_DEFAULT_SENDER", smtp_user)

    if not smtp_user or not smtp_pass:
        raise RuntimeError("Missing MAIL_USERNAME or MAIL_PASSWORD environment variables.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body)

    # Gmail SSL
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)


# ---------------------------
# Helpers
# ---------------------------
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(server, port) as smtp:
        if use_tls:
            smtp.starttls()
        smtp.login(username, password)
        smtp.send_message(msg)

from flask_login import current_user

def safe_render(template_name, **context):
    if current_user.is_authenticated and "user" not in context:
        context["user"] = current_user
    return render_template(template_name, **context)

from flask_login import login_required, current_user

@app.route("/dashboard/admin")
@app.route("/admin/dashboard")
@roles_required("admin", "organizer")
def admin_dashboard():
    events = Event.query.order_by(Event.date.asc()).all()
    return safe_render("admin_dashboard.html", title="Admin Dashboard", events=events)


def login_user(user: User):
    session.clear()
    session["user_id"] = user.id
    session["role"] = user.role

def allowed_file(filename: str) -> bool:
    if not filename or "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS


@app.before_request
def load_logged_in_user():
    user_id = session.get("user_id")
    if not user_id:
        g.user = None
    else:
        g.user = db.session.get(User, user_id)


@app.after_request
def add_header(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


# ---------------------------
# Routes
# ---------------------------
@app.route("/")
def home():
    # Check if user is logged in
    if current_user.is_authenticated:
        # Redirect to the correct dashboard based on role
        if current_user.role == "admin":
            return redirect(url_for("admin_dashboard"))
        elif current_user.role == "judge":
            return redirect(url_for("judge_dashboard"))
        else:
            return redirect(url_for("student_dashboard"))
            
    # If not logged in, go to login
    return redirect(url_for("login"))

from flask import redirect, url_for, flash, abort
from sqlalchemy import inspect
import os

import secrets
from flask import request, redirect, url_for, flash

from flask_login import login_required, current_user
from sqlalchemy import func

@app.route("/organizer/assign_reviewer/<int:project_id>", methods=["GET", "POST"])
@roles_required("admin", "organizer")
def organizer_assign_reviewer(project_id):
    project = Project.query.get_or_404(project_id)
    proj_spec = (project.specialization or "").strip()

    if request.method == "GET":
        # A) see how many judges/reviewers exist at all
        total_candidates = (
            User.query
            .filter(func.lower(User.role).in_(["judge", "reviewer"]))
            .count()
        )

        # B) see how many match specialization
        reviewers = (
            User.query
            .filter(func.lower(User.role).in_(["judge", "reviewer"]))
            .filter(func.lower(func.trim(User.specialization)) == proj_spec.lower())
            .all()
        )

        # C) extra: how many have NULL/empty specialization
        no_spec = (
            User.query
            .filter(func.lower(User.role).in_(["judge", "reviewer"]))
            .filter((User.specialization == None) | (func.trim(User.specialization) == ""))
            .count()
        )

        flash(
            f"Project spec='{proj_spec}'. Total judge/reviewer users={total_candidates}. "
            f"With empty spec={no_spec}. Matching={len(reviewers)}",
            "info"
        )

        return render_template(
            "admin_assign_judge.html",
            project=project,
            judges=reviewers,
            mode="reviewer"
        )



    assignee_id = request.form.get("assignee_id")  # must match <select name="assignee_id">
    if not assignee_id:
        flash("Please select a reviewer.", "error")
        return redirect(url_for("organizer_assign_reviewer", project_id=project.id))

    reviewer = User.query.get_or_404(int(assignee_id))

    token = secrets.token_urlsafe(32)
    project.reviewer_pending_id = reviewer.id
    project.reviewer_accept_token = token
    project.reviewer_status = "pending"
    project.reviewer_id = None

    db.session.commit()

    accept_url = url_for("reviewer_accept_assignment", token=token, _external=True)

    try:
        send_reviewer_assignment_email(reviewer.email, accept_url, project.name)
        flash("Assignment saved as pending and email was sent to the reviewer.", "success")
    except Exception as e:
        flash(f"Assignment saved as pending, but email failed to send: {e}", "error")

    return redirect(url_for("admin_assign_list", event_id=project.event_id))


@app.route("/reviewer/accept/<token>")
def reviewer_accept_assignment(token):
    project = Project.query.filter_by(reviewer_accept_token=token).first_or_404()

    # finalize assignment
    project.reviewer_id = project.reviewer_pending_id
    project.reviewer_pending_id = None
    project.reviewer_status = "accepted"
    project.reviewer_accept_token = None

    db.session.commit()
    flash("You accepted the review assignment.", "success")
    return redirect(url_for("dashboard"))  # choose your reviewer dashboard route


from flask_login import login_required, current_user

@app.post("/admin/projects/<int:project_id>/delete")
@login_required
def admin_delete_project(project_id):
    # Only admin
    if (current_user.role or "").lower() != "admin":
        flash("Unauthorized", "error")
        return redirect(url_for(home_for_role(current_user.role)))

    project = db.session.get(Project, project_id)
    if not project:
        flash("Project not found.", "error")
        return redirect(request.referrer or url_for("admin_dashboard"))

    event_id = project.event_id

    db.session.delete(project)
    db.session.commit()

    flash("Project deleted.", "success")
    return redirect(url_for("admin_assign_list", event_id=event_id))

from flask_login import login_required, current_user

@app.route("/admin/events/<int:event_id>/delete", methods=["POST"])
@login_required
def delete_event(event_id):
    # Allow only admin (use flask-login, not session)
    if (current_user.role or "").lower() != "admin":
        flash("Unauthorized", "error")
        return redirect(url_for(home_for_role(current_user.role)))

    event = Event.query.get_or_404(event_id)

    has_projects = Project.query.filter_by(event_id=event_id).first()
    if has_projects:
        flash("Cannot delete event because it has projects.", "error")
        return redirect(url_for("admin_dashboard"))

    db.session.delete(event)
    db.session.commit()
    flash("Event deleted successfully.", "success")
    return redirect(url_for("admin_dashboard"))




from werkzeug.security import check_password_hash
from flask_login import login_user
from flask import request, redirect, url_for, flash
from flask_login import login_user, logout_user, current_user
from werkzeug.security import check_password_hash
from flask import request, redirect, url_for, flash
from flask_login import login_user, logout_user, current_user
from functools import wraps
from flask import redirect, url_for, flash
from flask_login import login_required, current_user

def home_for_role(role: str) -> str:
    role = (role or "").lower()

    if role in ("admin", "organizer"):
        return "admin_dashboard"

    if role in ("judge", "reviewer"):
        return "judge_dashboard"   # or reviewer_dashboard if you have one

    # student
    return "student_dashboard"

from functools import wraps
from flask import redirect, url_for, flash, request
from flask_login import current_user

def roles_required(*roles):
    """Allow only logged-in users whose role is in roles."""
    roles = set(r.lower() for r in roles)

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(*args, **kwargs):
            # not logged in -> go to login (NOT register)
            if not current_user.is_authenticated:
                flash("Please log in to access this page.", "error")
                return redirect(url_for("login"))

            # logged in but wrong role
            if (current_user.role or "").lower() not in roles:
                flash("Access denied.", "error")
                # send them to THEIR dashboard instead of register
                return redirect(url_for(home_for_role(current_user.role)))

            return view_func(*args, **kwargs)
        return wrapper
    return decorator


@app.context_processor
def inject_globals():
    # fixes: home_for_role undefined, user undefined
    return {
        "home_for_role": home_for_role,
        "user": current_user,
    }

from flask import request, render_template, flash, redirect, url_for
from flask_login import login_user, current_user

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        # already logged in -> go to proper dashboard
        return redirect(url_for(home_for_role(current_user.role)))

    if request.method == "GET":
        return render_template("login.html")

    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):   # adapt to your password method
        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))

    login_user(user)
    if user.role == "admin":
        flash(f"Logged in successfully as organizer.", "success")
    else:
        flash(f"Logged in successfully as {user.role}.", "success")
    return redirect(url_for(home_for_role(user.role)))


from flask_login import logout_user


@app.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
    # 1. If the user clicked the "Yes, Log Out" button (POST request)
    if request.method == "POST":
        logout_user()
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("login"))

    # 2. If the user just clicked the "Logout" link (GET request)
    # Show the confirmation page first
    return render_template("logout_confirm.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return safe_render(
            "register.html",
            title="Register",
            page_css="register.css",
            specializations=SPECIALIZATIONS
        )

    full_name = (request.form.get("full_name") or "").strip()
    email = (request.form.get("email") or "").strip().lower()

    password = request.form.get("password") or ""

    # ✅ accept both: confirm_password (recommended) OR confirm (old)
    confirm_password = (
        request.form.get("confirm_password")
        or request.form.get("confirm")
        or ""
    )
    role = (request.form.get("role") or "").lower()
    specialization = (request.form.get("specialization") or "").strip()

    if role == "reviewer" and not specialization:
        flash("Registration failed: specialization is required for reviewers.", "error")
        return redirect(url_for("register"))
    if not full_name:
        flash("Registration failed: full name is required.", "error")
        return redirect(url_for("register"))

    if role not in ALLOWED_ROLES:
        flash("Registration failed: invalid role.", "error")
        return redirect(url_for("register"))

    if not EMAIL_RE.match(email):
        flash("Registration failed: invalid email format.", "error")
        return redirect(url_for("register"))

    if len(password) < 8:
        flash("Registration failed: password must be at least 8 characters.", "error")
        return redirect(url_for("register"))

    # ✅ compare with confirm_password
    if password != confirm_password:
        flash("Registration failed: passwords do not match.", "error")
        return redirect(url_for("register"))

    if specialization and specialization not in SPECIALIZATIONS:
        flash("Registration failed: invalid specialization.", "error")
        return redirect(url_for("register"))

    if User.query.filter_by(email=email).first():
        flash("Registration failed: email already exists.", "error")
        return redirect(url_for("register"))

    try:
        user = User(
            full_name=full_name,
            email=email,
            role=role,
            specialization=specialization if role in ("reviewer", "judge") else None
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash("Registration successful! Please log in.", "success")
        return redirect(url_for("login"))
    except Exception:
        db.session.rollback()
        flash("Registration failed due to a database error.", "error")
        return redirect(url_for("register"))



# --------- Student Dashboard
from flask_login import login_required, current_user

@app.get("/dashboard/student")
@login_required
def student_dashboard():
    if (current_user.role or "").lower() != "student":
        flash("Access denied (student only).", "error")
        return redirect(url_for(home_for_role(current_user.role)))

    projects = (
        Project.query
        .filter_by(student_id=current_user.id)   # <- IMPORTANT
        .order_by(Project.id.desc())
        .all()
    )

    return render_template("student_dashboard.html", projects=projects)



from flask_login import login_required, current_user


# ✅ THE RIGHT WAY
@app.route('/my-results/<int:project_id>')
def my_results(project_id):
    # This fetches the SPECIFIC project you clicked on
    project = Project.query.get_or_404(project_id)
    return render_template('my_results.html', project=project)



# --------- Student Submit Project (choose EVENT + upload)
from flask import request, flash, redirect, url_for
from flask_login import login_required, current_user

@app.route("/submit-project", methods=["GET", "POST"])
@login_required
def submit_project():
    # Student only
    if current_user.role != "student":
        flash("Access denied (student only).", "error")
        return redirect(url_for(home_for_role(current_user.role)))  # or just "student_dashboard" if you prefer

    if request.method == "GET":
        events = Event.query.order_by(Event.date.asc()).all()
        return safe_render(
            "submit_project.html",
            title="Submit Project",
            events=events,
            specializations=SPECIALIZATIONS
        )

    # POST
    name = (request.form.get("name") or "").strip()
    category = (request.form.get("category") or "").strip()
    description = (request.form.get("description") or "").strip()
    team_members = (request.form.get("team_members") or "").strip()
    contact_email = (request.form.get("contact_email") or "").strip()
    specialization = (request.form.get("specialization") or "").strip()
    event_id_raw = request.form.get("event_id")

    if not event_id_raw:
        flash("Submission failed: missing event.", "error")
        return redirect(url_for("submit_project"))

    event_id = int(event_id_raw)

    # Block if this student already has a project in this event
    existing = Project.query.filter_by(student_id=current_user.id, event_id=event_id).first()
    if existing:
        flash("You already submitted a project for this event. Only one project is allowed.", "error")
        return redirect(url_for("submit_project"))

    if not all([name, category, description, team_members, contact_email, event_id]):
        flash("Submission failed: missing fields.", "error")
        return redirect(url_for("submit_project"))

    if specialization and specialization not in SPECIALIZATIONS:
        flash("Submission failed: invalid specialization.", "error")
        return redirect(url_for("submit_project"))

    event = db.session.get(Event, event_id)
    if not event:
        flash("Submission failed: event not found.", "error")
        return redirect(url_for("submit_project"))

    # optional file upload
    file = request.files.get("project_file")
    saved_filename = None
    if file and file.filename:
        if not allowed_file(file.filename):
            flash(f"File type not allowed. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}", "error")
            return redirect(url_for("submit_project"))
        filename = secure_filename(file.filename)
        unique = secrets.token_hex(8)
        saved_filename = f"{unique}_{filename}"
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], saved_filename))

    new_project = Project(
        name=name,
        category=category,
        description=description,
        team_members=team_members,
        contact_email=contact_email,
        specialization=specialization if specialization else None,
        student_id=current_user.id,
        event_id=event.id,
        submission_filename=saved_filename,
        status="Pending",
        is_template=False
    )

    try:
        db.session.add(new_project)
        db.session.commit()
        flash("Project submitted successfully!", "success")
        return redirect(url_for("student_dashboard"))
    except Exception as e:
        db.session.rollback()
        flash(f"Submission failed: {str(e)}", "error")
        return redirect(url_for("submit_project"))

# --------- Judge Dashboard
from flask_login import login_required, current_user
from flask import abort
from flask_login import current_user

@app.route('/judge/dashboard')
@app.route('/dashboard/judge')
@login_required
@roles_required('judge', 'reviewer')
def judge_dashboard():
    # 1. ✅ FIX: Query the Project table directly
    # We find all projects where the 'judge_id' column matches the current user
    projects = Project.query.filter_by(judge_id=current_user.id).all()

    # 2. Identify which ones are already evaluated
    evaluated_ids = [p.id for p in projects if p.status == 'Evaluated']

    return render_template('judge_dashboard.html', projects=projects, evaluated_ids=evaluated_ids)



# Admin: Event details (view only)
from flask_login import login_required, current_user

@app.get("/admin/event/<int:event_id>")
@login_required
def event_details(event_id):
    if current_user.role != "admin":
        flash("Access denied.", "error")
        return redirect(url_for("login"))

    event = Event.query.get_or_404(event_id)
    projects = Project.query.filter_by(event_id=event_id, is_template=False).all()

    # You can still pass all judges, but assigning should use filtered list
    judges = User.query.filter_by(role='judge').all()

    return render_template(
        'event_details.html',
        event=event,
        projects=projects,
        judges=judges,
        specializations=SPECIALIZATIONS
    )


# Admin: list projects to assign (template optional; safe_render prevents crash)
@app.get("/admin/event/<int:event_id>/assign")
@roles_required("admin")
def admin_assign_list(event_id):
    event = db.session.get(Event, event_id)
    if not event:
        flash("Event not found.", "error")
        return redirect(url_for("admin_dashboard"))

    projects = Project.query.filter_by(event_id=event_id).all()
    judges = User.query.filter(User.role.in_(["judge", "reviewer"])).all()

    return safe_render("admin_assign_list.html",
                       title="Assign Reviewer",
                       event=event,
                       projects=projects,
                       judges=judges)

# Admin: assign judge to a specific project (POST) + send email with accept link
from flask import request, render_template, redirect, url_for, flash
import secrets

# add these imports at the top of app.py (if not already)
import secrets
import smtplib
from email.message import EmailMessage


# --------- Email helper (put once in app.py, not inside the route)
def send_email(to_email: str, subject: str, body: str):
    username = app.config.get("MAIL_USERNAME")
    password = app.config.get("MAIL_PASSWORD")
    server = app.config.get("MAIL_SERVER", "smtp.gmail.com")
    port = int(app.config.get("MAIL_PORT", 587))
    use_tls = bool(app.config.get("MAIL_USE_TLS", True))
    sender = app.config.get("MAIL_SENDER", username)

    if not username or not password:
        raise RuntimeError("MAIL_USERNAME / MAIL_PASSWORD not configured")

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(server, port) as smtp:
        if use_tls:
            smtp.starttls()
        smtp.login(username, password)
        smtp.send_message(msg)


# --------- Admin: Assign judge (pending + email)
from flask_login import login_required, current_user

@app.route("/admin/assign_judge/<int:project_id>", methods=["GET", "POST"])
@login_required
def admin_assign_judge(project_id):
    # Admin only (use flask-login user role, NOT session)
    if (current_user.role or "").lower() != "admin":
        flash("Access denied (admin only).", "error")
        return redirect(url_for(home_for_role(current_user.role)))  # or admin_dashboard if you prefer

    # Load project
    project = Project.query.get_or_404(project_id)
    proj_spec = (project.specialization or "").strip()

    # Show only judges with SAME specialization
    judges = (
        User.query
        .filter(func.lower(User.role).in_(["judge", "reviewer"]))   # ✅ allow both
        .filter(func.lower(func.trim(User.specialization)) == proj_spec.lower())
        .all()
    )

    flash(f"Found {len(judges)} matching judges/reviewers for specialization: {proj_spec}", "info")

    if request.method == "GET":
        return render_template("admin_assign_judge.html", project=project, judges=judges)

    # POST: create pending assignment + send email
    assignee_id = request.form.get("assignee_id")   # ✅ match the HTML
    if not assignee_id:
        flash("Please choose a reviewer.", "error")
        return redirect(url_for("admin_assign_judge", project_id=project.id))

    judge = User.query.get_or_404(int(assignee_id))


    # Safety: prevent assigning wrong specialization (tampered form)
    if (judge.specialization or "").strip() != (project.specialization or "").strip():
        flash("This judge does not match the project specialization.", "error")
        return redirect(url_for("admin_assign_judge", project_id=project.id))

    token = secrets.token_urlsafe(24)

    project.judge_pending_id = judge.id
    project.judge_accept_token = token
    project.judge_status = "pending"
    project.judge_id = None

    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        flash(f"Database error while saving pending assignment: {e}", "error")
        return redirect(url_for("admin_assign_judge", project_id=project.id))

    accept_link = url_for("judge_accept_assignment", token=token, _external=True)
    reject_link = url_for("judge_reject_assignment", token=token, _external=True)

    email_body = f"""Hello {judge.full_name},

        You have been invited to judge a project on SmartEval.

        Project: {project.name}
        Specialization: {project.specialization}

        Please respond:
        Accept: {accept_link}
        Reject: {reject_link}

        Thank you,
        SmartEval
        """

    try:
        send_email(
            to_email=judge.email,
            subject="SmartEval: Judge assignment request",
            body=email_body
        )
        flash("Assignment request sent to judge by email (pending acceptance).", "success")
    except Exception as e:
        flash(f"Assignment saved as pending, but email failed to send: {e}", "error")

    return redirect(url_for("admin_assign_list", event_id=project.event_id))



@app.route("/judge/accept/<token>")
def judge_accept_assignment(token):
    project = Project.query.filter_by(judge_accept_token=token).first_or_404()

    # optional safety: require login and judge role here
    # if g.user.role != "judge" or g.user.id != project.judge_pending_id: ...

    project.judge_id = project.judge_pending_id
    project.judge_pending_id = None
    project.judge_status = "accepted"
    project.judge_accept_token = None
    db.session.commit()

    flash("You accepted the assignment.", "success")
    return redirect(url_for("judge_dashboard"))

@app.route("/judge/reject/<token>")
def judge_reject_assignment(token):
    project = Project.query.filter_by(judge_accept_token=token).first_or_404()

    project.judge_id = None
    project.judge_pending_id = None
    project.judge_status = "rejected"
    project.judge_accept_token = None
    db.session.commit()

    flash("You rejected the assignment.", "info")
    return redirect(url_for("judge_dashboard"))


# --------- Create Event
from flask_login import login_required, current_user

@app.post("/api/events")
@roles_required("admin")
def create_event():
    name = request.form.get("name")
    date_str = request.form.get("date")
    tracks = request.form.get("tracks")
    description = request.form.get("description")

    if not name or not date_str:
        flash("Error: missing Name/Date.", "error")
        return redirect(url_for("admin_dashboard"))

    try:
        event_date_obj = datetime.strptime(date_str, "%Y-%m-%d")
        if event_date_obj.date() <= date.today():
            flash("Error: date must be in the future.", "error")
            return redirect(url_for("admin_dashboard"))

        new_event = Event(name=name, date=event_date_obj, tracks=tracks, description=description)
        db.session.add(new_event)
        db.session.commit()
        flash(f"Event '{name}' created successfully.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error: {str(e)}", "error")

    return redirect(url_for("admin_dashboard"))

# --------- Judge: Evaluation
@app.get("/evaluate/<int:project_id>")
def evaluation_page(project_id):
    auth_check = require_login()
    if auth_check:
        return auth_check
    if (current_user.role or "").lower() not in ("judge", "reviewer"):
        flash("Access denied. Reviewers only.", "error")
        return redirect(url_for(home_for_role(current_user.role)))


    project = Project.query.get_or_404(project_id)
    return safe_render("evaluation.html", title="Evaluate", project=project)


@app.route('/submit_evaluation/<int:project_id>', methods=['GET', 'POST'])
@login_required
def submit_evaluation(project_id):
    # 1. Fetch the project
    project = Project.query.get_or_404(project_id)

    # 2. Handle POST (When you click Submit)
    if request.method == 'POST':
        # Grab data from the FORM, not JSON
        innovation = request.form.get('innovation')
        clarity = request.form.get('clarity')
        completeness = request.form.get('completeness')
        comments = request.form.get('comments')

        # Validation: Ensure numbers exist and are valid
        try:
            innovation = int(innovation)
            clarity = int(clarity)
            completeness = int(completeness)
        except (TypeError, ValueError):
            flash("Error: Scores must be numbers between 1 and 10.", "error")
            return redirect(url_for('submit_evaluation', project_id=project_id))

        # 3. SAVE THE SCORES TO THE DATABASE
        project.innovation_score = innovation
        project.clarity_score = clarity
        project.completeness_score = completeness
        project.feedback = comments
        project.status = 'Graded'
        avg = (innovation + clarity + completeness) / 3
        project.average_score = round(avg, 1)
        # (Optional) Calculate Average if you use it
        # project.average_score = (innovation + clarity + completeness) / 3

        db.session.commit()

        # 4. Redirect back to Dashboard (Standard behavior)
        # Change 'judge_dashboard' to whatever your dashboard function name is
        return redirect(url_for('judge_dashboard'))

    # 3. Handle GET (When you just open the page)
    return render_template('evaluation.html', project=project)

@app.get("/debug/users")
@roles_required("admin")
def debug_users():
    users = User.query.with_entities(User.id, User.full_name, User.role, User.specialization).all()
    return jsonify([
        {"id": u[0], "name": u[1], "role": u[2], "spec": u[3]}
        for u in users
    ])

## -----------------
##  Routes for tests
## -----------------

@app.route('/api/my-projects', methods=['GET'])
@login_required
def get_judge_projects():
    # 1. Security Check: Ensure the user is a judge
    if current_user.role != 'judge':
        return jsonify({'error': 'Unauthorized'}), 403

    # 2. Query: Fetch only projects assigned to this specific judge
    #    (This satisfies the "Isolation" requirement of US 6.6)
    projects = Project.query.filter_by(judge_id=current_user.id).all()

    # 3. Format: Serialize the data for the test
    results = []
    for p in projects:
        results.append({
            'id': p.id,
            'project_name': p.name,  # The test explicitly checks for this key
            'description': p.description,
            'category': p.category
        })

    return jsonify(results), 200


@app.route('/api/evaluate/<int:project_id>', methods=['GET', 'POST'])
@login_required
def evaluate_project(project_id):
    # 1. Fetch Project
    project = Project.query.get_or_404(project_id)

    # --- HANDLING GET (Loading existing data) ---
    if request.method == 'GET':
        # Return the existing data so the judge can see it
        return jsonify({
            'ok': True,
            'innovation': getattr(project, 'innovation_score', 0), # Assumes you store these
            'clarity': getattr(project, 'clarity_score', 0),
            'completeness': getattr(project, 'completeness_score', 0),
            'comments': project.feedback,
            'status': project.status
        }), 200

    # --- HANDLING POST (Saving/Updating data) ---
    data = request.get_json()
    
    # 2. Modified Duplicate Check
    # We remove the block that returns 400, because we WANT to allow edits.
    # Instead, we just proceed to overwrite.

    # 3. Validation
    try:
        innovation = int(data.get('innovation', -1))
        clarity = int(data.get('clarity', -1))
        completeness = int(data.get('completeness', -1))
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid numbers', 'ok': False}), 400
    
    if not (0 <= innovation <= 10 and 0 <= clarity <= 10 and 0 <= completeness <= 10):
        return jsonify({'error': 'Scores must be 0-10', 'ok': False}), 400

    # 4. Save Data (Using Weighted Score from US 9.2)
    scores_dict = {
        'innovation': innovation,
        'clarity': clarity,
        'completeness': completeness
    }
    
    # Use your scoring_service logic for consistency
    project.average_score = calculate_weighted_score(scores_dict)
    
    # IMPORTANT: Save the individual scores so they can be viewed later
    project.innovation_score = innovation
    project.clarity_score = clarity
    project.completeness_score = completeness
    
    project.status = 'Evaluated' 
    project.feedback = data.get('comments')
    
    db.session.commit()
    
    return jsonify({'ok': True, 'message': 'Evaluation updated successfully'}), 200


@app.route('/api/evaluate', methods=['POST'])
@login_required
def evaluate_project_api():  # <--- RENAME THIS (was evaluate_project)
    data = request.get_json()
    if not data:
        return jsonify({'ok': False, 'error': 'No input data'}), 400

    project_id = data.get('project_id')
    project = db.session.get(Project, project_id) # Using session.get to avoid LegacyWarning
    if not project:
        return jsonify({'ok': False, 'error': 'Project not found'}), 404

    # 1. Check for Duplicate Submission (Fixes test_evaluate_duplicate)
    existing_eval = Evaluation.query.filter_by(
        judge_id=current_user.id, 
        project_id=project.id
    ).first()
    
    if existing_eval:
        return jsonify({'ok': False, 'error': 'You have already evaluated this project'}), 400

    # 2. Parse and Validate Scores (Fixes test_evaluate_api)
    try:
        innovation = int(data.get('innovation', -1))
        clarity = int(data.get('clarity', -1))
        completeness = int(data.get('completeness', -1))
    except (ValueError, TypeError):
        return jsonify({'ok': False, 'error': 'Scores must be numbers'}), 400

    if not (0 <= innovation <= 10 and 0 <= clarity <= 10 and 0 <= completeness <= 10):
        return jsonify({'ok': False, 'error': 'Scores must be between 0 and 10'}), 400

    # 3. Save Evaluation
    eval_entry = Evaluation(
        judge_id=current_user.id,
        project_id=project.id,
        innovation=innovation,
        clarity=clarity,
        completeness=completeness,
        feedback=data.get('comments', '')
    )
    db.session.add(eval_entry)
    
    # Update Project status for dashboard visibility
    project.status = 'Evaluated'
    
    db.session.commit()
    return jsonify({'ok': True, 'message': 'Evaluation saved successfully'}), 200

# ---------------------------
# Run
# ---------------------------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()          # creates tables if missing
        ensure_sqlite_columns()  # adds missing columns safely
        print("DB:", db_path)
        print("Uploads:", UPLOAD_FOLDER)

    app.run(debug=True)