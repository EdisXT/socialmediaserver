from datetime import date, datetime, timezone

from app import models, schemas

LEGACY = {
    "country": "Oldland",
    "city": "Oldtown",
    "start_date": date(2019, 4, 2),
    "end_date": date(2019, 4, 6),
}


def test_write_contract_ignores_legacy_keys(authorized_client, session):
    assert LEGACY.keys().isdisjoint(schemas.PostCreate.model_fields)
    fields = schemas.Post.model_json_schema()["properties"]
    assert all(fields[key]["deprecated"] for key in LEGACY)
    response = authorized_client.post("/posts/", json={
        "title": "A walk", "content": "Along the coast", "published": False,
        "country": "Oldland", "city": "Oldtown", "start_date": "invalid", "end_date": None,
    })
    assert response.status_code == 201
    row = session.get(models.Post, response.json()["id"])
    assert not row.published
    assert all(getattr(row, key) is None for key in LEGACY)


def test_historical_edit_preserves_metadata_media_tags_and_owner(authorized_client, session, test_user):
    original = models.Post(
        **LEGACY, title="Before", content="The first draft", user_id=test_user["id"],
        trip_type="Backpacking", image_url="/cover.jpg",
        images=[models.PostImage(image_url="/second.jpg")], tags=[models.Tag(name="alpine")],
    )
    session.add(original)
    session.commit()
    path = f"/posts/{original.id}"
    before = authorized_client.get(path).json()
    assert before["start_date"] == "2019-04-02"
    assert before["end_date"] == "2019-04-06"
    assert before["images"] and before["tags"]

    edit = {"title": "After", "content": "Updated", "published": False}
    response = authorized_client.put(path, json=edit)
    assert response.status_code == 200
    assert response.json() == {**before, **edit}

    # Even a stale client sending replacement or null metadata cannot alter it.
    response = authorized_client.put(path, json={
        "title": "Final", "content": "Updated", "country": None, "city": "Newtown",
        "start_date": "2030-01-01", "end_date": "2001-01-01", "user_id": 999,
    })
    assert response.status_code == 200
    session.expire_all()
    assert authorized_client.get(path).json() == {**before, **edit, "title": "Final"}
    assert {key: getattr(original, key) for key in LEGACY} == LEGACY


def test_search_and_deprecated_filters(authorized_client, session, test_user):
    old = models.Post(
        **LEGACY, title="Ridgeline", content="Clouds lifted", trip_type="Camping",
        tags=[models.Tag(name="summit")], user_id=test_user["id"],
        created_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    new = models.Post(title="Beach", content="Waves", user_id=test_user["id"])
    session.add_all([old, new])
    session.flush()
    session.add(models.Vote(post_id=old.id, user_id=test_user["id"]))
    session.commit()

    def ids(**params):
        response = authorized_client.get("/posts/", params=params)
        assert response.status_code == 200
        return [entry["Post"]["id"] for entry in response.json()]

    for term in ["RIDGE", "clouds", "#summit", "summit", "camp"]:
        assert ids(search=term) == [old.id]
    for term in ["Oldland", "Oldtown"]:
        assert ids(search=term) == []
    for term in ["", "  ", "#"]:
        assert ids(search=term) == [new.id, old.id]
    assert ids(country="other", city="other", start_date="invalid", end_date="1990-01-01") == [new.id, old.id]
    assert ids(sort="most_liked", limit=1) == [old.id]
    assert ids(sort="oldest", skip=1, limit=1) == [new.id]
    assert ids(trip_type="camp", user_id=test_user["id"]) == [old.id]
