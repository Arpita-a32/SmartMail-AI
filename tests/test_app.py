
from app import app


def test_home_page():
    app.config["TESTING"] = True

    with app.test_client() as client:
        response = client.get("/")
        assert response.status_code == 200


def test_spam_message():
    with app.test_client() as client:
        response = client.post("/", data={
            "message": "Congratulations! You won a free prize. Click now!"
        })
        assert response.status_code == 200


def test_normal_message():
    with app.test_client() as client:
        response = client.post("/", data={
            "message": "Hello, please send me the assignment notes."
        })
        assert response.status_code == 200
