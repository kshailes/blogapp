def test_register_lowercases_email(client):
    body = {"name": "test", "email": "Test@x.com", "password": "hahahaha"}
    response = client.post("v1/auth/register", json=body)
    assert response.status_code == 201
    assert response.json().get("email") == "test@x.com"


def test_register_twice_gives_409(client):
    body = {"name": "test", "email": "Test@x.com", "password": "hahahaha"}
    response = client.post("v1/auth/register", json=body)
    response = client.post("v1/auth/register", json=body)
    assert response.status_code == 409
    assert response.json().get("error").get("code") == "conflict"
