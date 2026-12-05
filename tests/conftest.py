import pytest

from src.app import create_app


@pytest.fixture()
def app():
    application = create_app()
    application.config.update(TESTING=True)
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def chat(client):
    """Send turns within one conversation; returns the JSON body."""
    session = {"id": None}

    def send(message):
        response = client.post("/api/chat", json={"message": message, "session_id": session["id"]})
        assert response.status_code == 200
        body = response.get_json()
        session["id"] = body["session_id"]
        return body

    return send


def statuses(body):
    return [a["status"] for a in body["actions"]]
