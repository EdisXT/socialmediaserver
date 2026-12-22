from datetime import datetime, timedelta, timezone
from time import perf_counter

from sqlalchemy import event

from app import models as m


def rows(client, route, **params):
    response = client.get("/posts/" + route, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def ids(client, route, **params):
    return [item["Post"]["id"] for item in rows(client, route, **params)]


def test_feeds_require_auth(client):
    for path in ("/posts/feed", "/posts/recommended"):
        assert client.get(path).status_code == 401


def test_bounds_and_empty(authorized_client):
    for route in ("feed", "recommended"):
        for query in ("limit=0", "limit=51", "skip=-1"):
            assert authorized_client.get(f"/posts/{route}?{query}").status_code == 422
        assert rows(authorized_client, route, limit=50) == []


def test_ranking_visibility_and_follow_changes(authorized_client, session, test_user):
    client = authorized_client
    a = test_user["id"]
    authors = [m.User(email=f"{name}@example.com", password="unused", username=name)
               for name in ("B", "C", "D")]
    session.add_all(authors)
    session.flush()
    b, c, d = [user.id for user in authors]
    now = datetime.now(timezone.utc)

    def add(owner, age=0, published=True):
        post = m.Post(user_id=owner, title="Story", content="Along the coast", published=published,
                      created_at=now - timedelta(days=age))
        session.add(post)
        session.flush()
        return post

    popular = add(b, 29)
    popular.tags = [m.Tag(name="sea"), m.Tag(name="sun")]
    popular.images = [m.PostImage(image_url=f"/{i}.jpg") for i in range(2)]
    older = add(c, 31)
    first, second = add(c), add(d)
    yesterday = add(c, 1)
    add(b, published=False)
    add(c, published=False)
    for post, voters in ((popular, [a, c]), (older, [a, b, d])):
        session.add_all(m.Vote(post_id=post.id, user_id=user) for user in voters)
    session.add_all(m.Comment(post_id=popular.id, user_id=user, content="Hi") for user in (a, b, c))
    session.add(m.Bookmark(post_id=popular.id, user_id=a))
    session.commit()
    order = [popular.id, second.id, first.id, yesterday.id, older.id]
    assert not rows(client, "feed")
    assert ids(client, "recommended") == order
    assert sum((ids(client, "recommended", skip=i, limit=2) for i in (0, 2, 4)), []) == order
    result = rows(client, "recommended")[0]
    assert result["votes"] == 2 and result["comments_count"] == 3
    assert result["is_liked"] and result["is_bookmarked"] and not result["is_following_owner"]
    assert len(result["Post"]["images"]) == len(result["Post"]["tags"]) == 2
    assert set(result["Post"]["owner"]) == {"id", "username", "profile_picture"}
    assert not session.query(m.Follow).count()

    own = add(a, published=False)
    session.commit()
    assert ids(client, "", search="#sea") == [popular.id]
    assert set(ids(client, "", search="coast")) == set(order + [own.id])
    assert set(ids(client, "explore")) == set(order + [own.id])
    assert ids(client, "", user_id=b) == [popular.id]
    assert ids(client, "feed") == [own.id]
    for _ in range(2):
        assert client.post(f"/users/{b}/follow").status_code == 201
        assert ids(client, "feed") == [own.id, popular.id]
        assert rows(client, "feed")[1]["is_following_owner"]
        assert ids(client, "recommended") == order[1:]
        assert client.delete(f"/users/{b}/follow").status_code == 204
        assert ids(client, "recommended") == order
        assert ids(client, "feed") == [own.id]


def test_page_query_count(authorized_client, session, test_user, test_user2):
    now = datetime.now(timezone.utc)
    for owner in (test_user, test_user2):
        session.add_all(m.Post(user_id=owner["id"], title="Trip", content=str(i), created_at=now)
                        for i in range(100))
    session.commit()
    connection = session.connection()
    timings = []

    def measure(conn, cursor, statement, params, context, many):
        timings.append(perf_counter() - context.started)

    def begin(conn, cursor, statement, params, context, many):
        context.started = perf_counter()

    event.listen(connection, "before_cursor_execute", begin)
    event.listen(connection, "after_cursor_execute", measure)
    try:
        for route, last in (("feed", 100), ("recommended", 200)):
            for size in (1, 10, 50):
                timings.clear()
                assert ids(authorized_client, route, limit=size) == list(range(last, last-size, -1))
                print(route, size, len(timings), "queries", round(sum(timings)*1000, 2), "ms SQL")
                assert len(timings) <= 5  # auth, posts, owners, images, tags
            assert ids(authorized_client, route, skip=10)[0] == last - 10
    finally:
        event.remove(connection, "before_cursor_execute", begin)
        event.remove(connection, "after_cursor_execute", measure)
