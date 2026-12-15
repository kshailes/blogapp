def test_ready_when_db_is_up(client):
    response = client.get("/ready")
    assert response.status_code == 200


def test_ready_is_503_when_db_is_down(client):
    from sqlalchemy.exc import OperationalError

    from app.database import get_db
    from app.main import app

    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
