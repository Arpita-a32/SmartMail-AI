
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash
)
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import sqlite3
import secrets
import hashlib
import smtplib
import os
import joblib

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "local-development-secret-change-before-deployment"
)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax"
)

# MODEL
MODEL_PATH = os.path.join(
    app.root_path, "models", "spam_model.pkl"
)

if not os.path.exists(MODEL_PATH):
    raise FileNotFoundError(
        "Model missing. Run python train_model.py first."
    )

model = joblib.load(MODEL_PATH)

# DATABASE
INSTANCE_DIR = os.path.join(app.root_path, "instance")
os.makedirs(INSTANCE_DIR, exist_ok=True)

DATABASE = os.path.join(INSTANCE_DIR, "smartmail.db")


def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with get_db_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash TEXT UNIQUE NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)


init_db()


# TEMPLATE HELPER
def render_page(page, **kwargs):
    return render_template(
        "index.html",
        page=page,
        **kwargs
    )


# LOGIN PROTECTION
def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


# EMAIL CONFIGURATION
def send_reset_email(email, reset_link):
    mail_server = os.environ.get("MAIL_SERVER")
    mail_port = int(os.environ.get("MAIL_PORT", "465"))
    mail_username = os.environ.get("MAIL_USERNAME")
    mail_password = os.environ.get("MAIL_PASSWORD")
    mail_from = os.environ.get("MAIL_FROM")

    if not all([
        mail_server, mail_username,
        mail_password, mail_from
    ]):
        print("\nPASSWORD RESET LINK (LOCAL DEVELOPMENT):")
        print(reset_link)
        print()
        return

    message = EmailMessage()
    message["Subject"] = "SmartMail AI Password Reset"
    message["From"] = mail_from
    message["To"] = email

    message.set_content(
        "Reset your SmartMail AI password:\n\n"
        + reset_link
        + "\n\nThis link expires in 15 minutes."
    )

    with smtplib.SMTP_SSL(mail_server, mail_port) as server:
        server.login(mail_username, mail_password)
        server.send_message(message)


# SIGNUP
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required.", "error")
            return redirect(url_for("signup"))

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
            return redirect(url_for("signup"))

        try:
            with get_db_connection() as connection:
                connection.execute(
                    """
                    INSERT INTO users (name, email, password_hash)
                    VALUES (?, ?, ?)
                    """,
                    (name, email, generate_password_hash(password))
                )

        except sqlite3.IntegrityError:
            flash("Unable to create account. Try another email.", "error")
            return redirect(url_for("signup"))

        flash("Account created successfully. Please login.", "success")
        return redirect(url_for("login"))

    return render_page("signup")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with get_db_connection() as connection:
            user = connection.execute(
                "SELECT * FROM users WHERE email = ?",
                (email,)
            ).fetchone()

        if user and check_password_hash(
            user["password_hash"], password
        ):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]

            return redirect(url_for("home"))

        flash("Invalid email or password.", "error")

    return render_page("login")


# LOGOUT
@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for("login"))


# FORGOT PASSWORD
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()

        with get_db_connection() as connection:
            user = connection.execute(
                "SELECT id, email FROM users WHERE email = ?",
                (email,)
            ).fetchone()

            if user:
                connection.execute(
                    "DELETE FROM password_reset_tokens WHERE user_id = ?",
                    (user["id"],)
                )

                token = secrets.token_urlsafe(32)
                token_hash = hashlib.sha256(
                    token.encode("utf-8")
                ).hexdigest()

                expiry = (
                    datetime.now(timezone.utc)
                    + timedelta(minutes=15)
                ).isoformat()

                connection.execute(
                    """
                    INSERT INTO password_reset_tokens
                    (user_id, token_hash, expires_at)
                    VALUES (?, ?, ?)
                    """,
                    (user["id"], token_hash, expiry)
                )

                reset_link = url_for(
                    "reset_password",
                    token=token,
                    _external=True
                )

                try:
                    send_reset_email(user["email"], reset_link)
                except Exception:
                    app.logger.exception(
                        "Could not send reset email"
                    )

        flash(
            "If an account matches that email, reset instructions will be sent.",
            "success"
        )
        return redirect(url_for("forgot_password"))

    return render_page("forgot_password")


# RESET PASSWORD
@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    with get_db_connection() as connection:
        record = connection.execute(
            """
            SELECT * FROM password_reset_tokens
            WHERE token_hash = ?
            """,
            (token_hash,)
        ).fetchone()

        if not record:
            flash("Invalid or already-used reset link.", "error")
            return redirect(url_for("forgot_password"))

        expiry = datetime.fromisoformat(record["expires_at"])

        if datetime.now(timezone.utc) > expiry:
            connection.execute(
                "DELETE FROM password_reset_tokens WHERE id = ?",
                (record["id"],)
            )
            flash("Reset link expired. Request another link.", "error")
            return redirect(url_for("forgot_password"))

        if request.method == "POST":
            password = request.form.get("password", "")
            confirm_password = request.form.get(
                "confirm_password", ""
            )

            if len(password) < 8:
                flash("Password must be at least 8 characters.", "error")
                return redirect(
                    url_for("reset_password", token=token)
                )

            if password != confirm_password:
                flash("Passwords do not match.", "error")
                return redirect(
                    url_for("reset_password", token=token)
                )

            new_hash = generate_password_hash(password)

            connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (new_hash, record["user_id"])
            )

            connection.execute(
                "DELETE FROM password_reset_tokens WHERE user_id = ?",
                (record["user_id"],)
            )

            flash("Password updated. Please login.", "success")
            return redirect(url_for("login"))

    return render_page(
        "reset_password",
        token=token
    )


# DASHBOARD AND SPAM DETECTION
@app.route("/", methods=["GET", "POST"])
@login_required
def home():
    prediction = None
    message = ""
    confidence = None

    if request.method == "POST":
        message = request.form.get("message", "").strip()

        if message:
            prediction = model.predict([message])[0]

            if hasattr(model, "predict_proba"):
                probabilities = model.predict_proba([message])[0]
                confidence = round(
                    max(probabilities) * 100, 2
                )
        else:
            prediction = "EMPTY"

    return render_page(
        "dashboard",
        prediction=prediction,
        message=message,
        confidence=confidence
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
