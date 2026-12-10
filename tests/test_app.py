
import pytest
import app as smartmail
from werkzeug.security import generate_password_hash


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Create a separate database for testing
    test_db = tmp_path / "test_smartmail.db"
    monkeypatch.setattr(smartmail, "DATABASE", str(test_db))

    smartmail.init_db()

    smartmail.app.config.update(
        TESTING=True,
        SECRET_KEY="test-secret-key"
    )

    with smartmail.app.test_client() as client:

        # Create test user
        with smartmail.get_db_connection() as connection:
            connection.execute(
                """
                INSERT INTO users (name, email, password_hash)
                VALUES (?, ?, ?)
                """,
                (
                    "Test User",
                    "test@example.com",
                    generate_password_hash("TestPassword123")
                )
            )

        # Login before dashboard testing
        response = client.post(
            "/login",
            data={
                "email": "test@example.com",
                "password": "TestPassword123"
            }
        )

        assert response.status_code == 302

        yield client


def test_home_page(client):
    response = client.get("/")
    assert response.status_code == 200


def test_spam_message(client):
    response = client.post(
        "/",
        data={
            "message": "Congratulations! You won a free prize. Claim now!"
        }
    )
    assert response.status_code == 200


def test_normal_message(client):
    response = client.post(
        "/",
        data={
            "message": "Hello, please send me the assignment notes."
        }
    )
    assert response.status_code == 200


def test_login_page():
    response = smartmail.app.test_client().get("/login")
    assert response.status_code == 200


def test_signup_page():
    response = smartmail.app.test_client().get("/signup")
    assert response.status_code == 200


def test_forgot_password_page():
    response = smartmail.app.test_client().get("/forgot-password")
    assert response.status_code == 200


def test_dashboard_requires_login():
    response = smartmail.app.test_client().get("/")
    assert response.status_code == 302
