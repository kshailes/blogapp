

def create_post(client, headers, title="Hello", body="Hello world"):
    response = client.post(
        "/v1/posts", headers=headers, json={"title": title, "body": body}
    )
    assert response.status_code == 201
    return response.json()


def test_author_comes_from_token(client, make_user):
    user = make_user("test@x.com")
    post = create_post(client, user["headers"])
    assert post["author_id"] == user["id"]


def test_stranger_cannot_edit(client, make_user):
    user1 = make_user("test1@x.com")
    post = create_post(client, user1["headers"])
    user2 = make_user("test2@x.com")
    response = client.patch(
        f"/v1/posts/{post['id']}",
        json={"title": "new title", "body": "new body"},
        headers=user2["headers"],
    )
    assert response.status_code == 403


def test_admin_can_delete_others_post(client, make_user):
    user = make_user("test1@x.com")
    post = create_post(client, user["headers"])
    admin = make_user("test2@x.com", role="admin")
    response = client.delete(f"/v1/posts/{post['id']}", headers=admin["headers"])
    assert response.status_code == 204


def test_create_without_token(client):
    response = client.post("/v1/posts")
    assert response.status_code == 401


def test_missing_post(client, make_user):
    user = make_user("test1@x.com")
    response = client.get("/v1/posts/234", headers=user["headers"])
    assert response.status_code == 404


def test_author_change_title(client, make_user):
    user = make_user("test1@x.com")
    post = create_post(client, user["headers"])
    response = client.patch(
        f"/v1/posts/{post['id']}", headers=user["headers"], json={"title": "new title"}
    )
    assert response.status_code == 200
    assert response.json()["title"] == "new title"
    assert response.json()["body"] == "Hello world"


def test_admin_cannot_edit(client, make_user):
    user = make_user("test1@x.com")
    post = create_post(client, user["headers"])
    admin = make_user("test2@x.com", role="admin")
    response = client.patch(
        f"/v1/posts/{post['id']}", headers=admin["headers"], json={"title": "new title"}
    )
    assert response.status_code == 403


def test_blank_title(client, make_user):
    user = make_user("test1@x.com")
    post = create_post(client, user["headers"])
    response = client.patch(
        f"/v1/posts/{post['id']}", headers=user["headers"], json={"title": "   "}
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.title"


def test_delete_twice(client, make_user):
    user = make_user("test1@x.com")
    post = create_post(client, user["headers"])
    response = client.delete(f"/v1/posts/{post['id']}", headers=user["headers"])
    assert response.status_code == 204
    response = client.delete(f"/v1/posts/{post['id']}", headers=user["headers"])
    assert response.status_code == 404
