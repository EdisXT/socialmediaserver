from app import models as m, oauth2


def headers(user):
    return {"Authorization": "Bearer " + oauth2.create_access_token({"user_id": user["id"]})}


def test_unpublish_hides_every_read_and_preserves_history(client, session, test_user, test_user2):
    author, other = headers(test_user), headers(test_user2)
    post = m.Post(title="Archive", content="Story", user_id=test_user["id"],
                  images=[m.PostImage(image_url="/local.jpg")], tags=[m.Tag(name="trip")])
    session.add(post)
    session.commit()
    pid, tag, image = post.id, post.tags[0].id, post.images[0].id
    path = f"/posts/{pid}"
    body = {"title": "Archive", "content": "Story", "published": False}
    comment = {"post_id": pid, "content": "A reply"}
    reply = client.post("/comments/", headers=other, json=comment)
    assert reply.status_code == 201
    cid = reply.json()["id"]
    assert client.post("/bookmarks/", headers=other, json={"post_id": pid}).status_code == 201
    assert client.post("/likes/", headers=other, json={"post_id": pid, "dir": 1}).status_code == 201
    assert client.post(f"/users/{test_user['id']}/follow", headers=other).status_code == 201
    notice = m.Notification(user_id=test_user2["id"], actor_id=test_user["id"], type="comment", post_id=pid)
    session.add(notice)
    session.commit()
    assert len(client.get("/bookmarks/", headers=other).json()) == 1
    assert client.put(path, headers=author, json=body).status_code == 200
    for url in (path, path+"/images", f"/tags/post/{pid}", f"/comments/post/{pid}"):
        assert client.get(url).status_code == 401
        assert client.get(url, headers=author).status_code == 200
        assert client.get(url, headers=other).status_code == 404
    for url in ("/bookmarks/", "/notifications/", "/posts/", "/posts/feed", "/posts/explore",
                "/posts/recommended", "/posts/?search=trip", f"/posts/?user_id={test_user['id']}"):
        response = client.get(url, headers=other)
        assert response.json() == [] and response.headers["Cache-Control"] == "no-store"
    assert client.get("/notifications/unread-count", headers=other).json()["unread_count"] == 0
    assert client.patch(f"/notifications/{notice.id}/read", headers=other).status_code == 404
    assert client.patch("/notifications/read-all", headers=other).status_code == 200
    picture = {"image_url": "https://res.cloudinary.com/x1x2g1sa/image/upload/v1/a.jpg"}
    for method, url, payload in [
        ("PUT", path, body), ("DELETE", path, None), ("POST", path+"/images", picture),
        ("DELETE", f"{path}/images/{image}", None),
        ("POST", "/likes/", {"post_id": pid, "dir": 1}), ("POST", "/likes/", {"post_id": pid, "dir": 0}),
        ("POST", "/comments/", comment), ("DELETE", f"/comments/{cid}", None),
        ("PUT", f"/comments/{cid}", {"content": "changed"}),
        ("POST", "/bookmarks/", {"post_id": pid}), ("DELETE", f"/bookmarks/{pid}", None),
        ("POST", "/tags/attach", {"post_id": pid, "tag_id": tag}),
        ("DELETE", f"/tags/post/{pid}/tag/{tag}", None),
    ]:
        assert client.request(method, url, headers=other, json=payload).status_code == 404, url
    session.expire_all()
    assert not notice.is_read and not post.published
    assert session.query(m.Comment).one().content == "A reply"
    for model in (m.Vote, m.Bookmark, m.PostImage, m.PostTag):
        assert session.query(model).count() == 1
    assert client.put(path, headers=author, json={**body, "published": True}).status_code == 200
    assert client.get("/bookmarks/", headers=other).json()[0]["id"] == pid
    assert client.get("/posts/feed", headers=other).json()[0]["is_liked"]
    assert client.get("/notifications/unread-count", headers=other).json()["unread_count"] == 1


def test_owner_actions_and_interaction_identity(client, test_user, test_user2):
    owner, viewer = headers(test_user), headers(test_user2)
    pid = client.post("/posts/", headers=owner, json={"title": "A", "content": "Story"}).json()["id"]
    tag = client.post("/tags/", headers=viewer, params={"name": "Trip"}).json()["id"]
    data = {"post_id": pid, "tag_id": tag}
    picture = {"image_url": "https://res.cloudinary.com/x1x2g1sa/image/upload/v1/test.jpg"}
    images = f"/posts/{pid}/images"
    for url, body in [("/tags/attach", data), (images, picture)]:
        assert client.post(url, headers=viewer, json=body).status_code == 403
        assert client.post(url, headers=owner, json=body).status_code == 201
    img = client.get(images, headers=viewer).json()[0]["id"]
    for url in (f"/tags/post/{pid}/tag/{tag}", f"{images}/{img}"):
        assert client.delete(url, headers=viewer).status_code == 403
        assert client.delete(url, headers=owner).status_code == 204
    comment = client.post("/comments/", headers=viewer, json={
        "post_id": pid, "content": "My reply", "user_id": test_user["id"]}).json()
    assert comment["user_id"] == test_user2["id"]
    url = f"/comments/{comment['id']}"
    assert client.put(url, headers=owner, json={"content": "No"}).status_code == 403
    assert client.delete(url, headers=owner).status_code == 403
    assert client.put(url, headers=viewer, json={"content": "Updated"}).status_code == 200
    assert client.delete(url, headers=viewer).status_code == 204
    assert client.post("/likes/", headers=viewer, json={"post_id": pid, "dir": -1}).status_code == 422
    assert client.post("/comments/", headers=viewer, json={"post_id": pid, "content": " "}).status_code == 422
    assert client.post("/tags/", headers=owner, params={"name": " "}).status_code == 422
    assert client.post("/posts/", headers=owner, json={"title": " ", "content": "A"}).status_code == 422


def test_account_details(client, test_user, test_user2):
    path = f"/users/{test_user['id']}"
    assert client.get(path).status_code == 401
    assert set(client.get(path, headers=headers(test_user2)).json()) == {"id", "username", "profile_picture"}
    assert client.get("/users/me", headers=headers(test_user)).json()["email"] == test_user["email"]
    assert client.put("/users/profile", headers=headers(test_user2),
                      json={"username": test_user["username"]}).status_code == 409


def test_profile_email_is_private_and_read_only(client, test_user, test_user2, test_posts):
    owner, viewer = headers(test_user), headers(test_user2)
    profile = f"/users/{test_user['id']}/profile"
    assert client.get(profile).status_code == 401
    assert client.get("/users/me").status_code == 401
    for path in (profile, "/users/search?query=testuser", "/users/suggestions",
                 f"/posts/?user_id={test_user['id']}", f"/posts/{test_posts[0].id}"):
        response = client.get(path, headers=viewer)
        assert response.status_code == 200 and response.json()
        assert '"email"' not in response.text
        assert test_user["email"] not in response.text

    result = client.put("/users/profile", headers=owner,
                        json={"email": "changed@example.com", "bio": "Updated"})
    assert result.status_code == 200
    assert result.json()["bio"] == "Updated"
    assert client.get("/users/me", headers=owner).json()["email"] == test_user["email"]
    assert client.get("/users/me", headers=viewer).json()["email"] == test_user2["email"]


def test_other_account_cannot_remove_interactions_or_clear_notifications(client, session, test_user, test_user2):
    owner, viewer = headers(test_user), headers(test_user2)
    post = client.post("/posts/", headers=owner, json={"title": "Trip", "content": "Trip"}).json()
    pid = post["id"]
    assert client.post("/bookmarks/", headers=viewer, json={"post_id": pid}).status_code == 201
    assert client.post("/likes/", headers=viewer, json={"post_id": pid, "dir": 1}).status_code == 201
    notice = client.get("/notifications/", headers=owner).json()[0]
    assert client.delete(f"/bookmarks/{pid}", headers=owner).status_code == 404
    assert client.post("/likes/", headers=owner, json={"post_id": pid, "dir": 0}).status_code == 404
    assert client.patch(f"/notifications/{notice['id']}/read", headers=viewer).status_code == 404
    assert client.patch("/notifications/read-all", headers=viewer).status_code == 200
    assert client.get("/notifications/unread-count", headers=owner).json()["unread_count"] == 1
    assert client.get("/posts/", headers=viewer).json()[0]["is_liked"]
    assert client.get("/bookmarks/", headers=viewer).json()[0]["id"] == pid
    assert session.query(m.Vote).one().user_id == session.query(m.Bookmark).one().user_id == test_user2["id"]
