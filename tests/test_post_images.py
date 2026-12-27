import pytest

from app import models


@pytest.mark.parametrize("cover", [None, "https://example.invalid/cover.jpg"])
def test_all_post_views_preserve_media(authorized_client, session, test_user, cover):
    attachment = "https://example.invalid/attached.jpg"
    owner = test_user["id"]
    post = models.Post(title="Archive", content="Trip", user_id=owner, image_url=cover,
                       images=[models.PostImage(image_url=attachment)])
    session.add(post)
    session.flush()
    session.add(models.Bookmark(post_id=post.id, user_id=owner))
    session.commit()

    for path in ("/posts/feed", "/posts/explore", "/posts/?search=Archive", f"/posts/?user_id={owner}",
                 f"/posts/{post.id}", "/bookmarks/"):
        response = authorized_client.get(path)
        assert response.status_code == 200, path
        data = response.json()
        row = data[0] if isinstance(data, list) else data
        item = row.get("Post", row)
        assert item["image_url"] == cover
        assert [image["image_url"] for image in item["images"]] == [attachment]
        if path == "/bookmarks/":
            assert "owner" not in item


def test_media_write_policy(authorized_client, session, test_user, monkeypatch):
    from app.config import settings

    # Change only policy inputs. The DB fixture and TestClient stay isolated.
    monkeypatch.setattr(settings, "frontend_url", "https://emberlylife.net")
    monkeypatch.setattr(settings, "api_url", "https://api.emberlylife.net")
    monkeypatch.setattr(settings, "allow_local_media", True)
    cloud = "https://res.cloudinary.com/x1x2g1sa/image/upload/v123/photo.jpg"
    key = "/__vortex_photos__/12345678-1234-4123-8123-123456789abc"
    body = {"title": "Cloud", "content": "Trip", "image_url": cloud}
    created = authorized_client.post("/posts/", json=body)
    assert created.status_code == 201
    path = f"/posts/{created.json()['id']}"
    assert authorized_client.put(path, json=body).status_code == 200
    assert authorized_client.post(path + "/images", json={"image_url": cloud}).status_code == 201
    assert authorized_client.put("/users/profile", json={"profile_picture": cloud}).status_code == 200

    for value in (key, "http://localhost:5500" + key, "https://emberlylife.net" + key,
                  "blob:http://127.0.0.1:5500/id", "data:image/png;base64,AAAA",
                  "https://res.cloudinary.com.invalid/image/upload/test.jpg"):
        invalid = {**body, "image_url": value}
        assert authorized_client.post("/posts/", json=invalid).status_code == 422
        assert authorized_client.put(path, json=invalid).status_code == 422
        assert authorized_client.post(path + "/images", json={"image_url": value}).status_code == 422
        assert authorized_client.put("/users/profile", json={"profile_picture": value}).status_code == 422

    session.expire_all()
    assert session.query(models.Post).one().image_url == cloud
    assert session.query(models.PostImage).one().image_url == cloud
    assert session.get(models.User, test_user["id"]).profile_picture == cloud


def test_development_media_requires_explicit_local_configuration(monkeypatch):
    from app.config import Settings, settings

    assert Settings.model_fields["allow_local_media"].default is False
    monkeypatch.setattr(settings, "frontend_url", "http://localhost:5500")
    monkeypatch.setattr(settings, "api_url", "http://127.0.0.1:8000")
    monkeypatch.setattr(settings, "allow_local_media", False)
    assert not settings.local_media_enabled
    monkeypatch.setattr(settings, "allow_local_media", True)
    assert settings.local_media_enabled
    for field, value in (("api_url", "https://api.emberlylife.net"),
                         ("frontend_url", "https://www.emberlylife.net"),
                         ("database_hostname", "remote.invalid")):
        with monkeypatch.context() as patch:
            patch.setattr(settings, field, value)
            assert not settings.local_media_enabled
