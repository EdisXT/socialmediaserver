"""Run only in a fresh, self-created cluster. No existing database is a target."""
import os

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from live_messaging import cluster, ROOT


def rehearse():
    with cluster(seed=False):
        from app.database import engine
        assert engine.url.host == "127.0.0.1" and engine.url.database == "live_test"
        cfg = Config(str(ROOT / "alembic.ini"))
        command.upgrade(cfg, "head")
        with engine.begin() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "1a5ec1408e23"
            db.execute(text("CREATE SCHEMA historical"))
        print("Empty database to head passed")

        # Rehearse the final historical migration separately with existing rows.
        os.environ["PGOPTIONS"] = "-c search_path=historical"
        engine.dispose()
        command.upgrade(cfg, "15d8e36088bb")
        tables = ("posts", "messages", "notifications", "comments", "bookmarks", "votes",
                  "post_images", "tags", "post_tags", "follows")

        def snapshot(db):
            assert db.scalar(text("SELECT current_schema()")) == "historical"
            return [db.execute(text(f"SELECT * FROM {table}")).all() for table in tables] + [
                db.execute(text("SELECT id,email,password,username,created_at FROM users ORDER BY id")).all()
            ]

        with engine.begin() as db:
            db.execute(text("""
                INSERT INTO users (email,password,username)
                  VALUES ('a@example.com','test','a'),('b@example.com','test','b');
                INSERT INTO posts (title,content,user_id,country,city,start_date,end_date,image_url,published)
                  VALUES ('Trip','Archive',1,'US','Portland','2020-05-01','2020-05-02','/old.jpg',false);
                INSERT INTO messages (sender_id,receiver_id,content) VALUES (1,2,'hello');
                INSERT INTO notifications (user_id,actor_id,type) VALUES (2,1,'message');
                INSERT INTO comments (user_id,post_id,content) VALUES (2,1,'reply');
                INSERT INTO bookmarks (user_id,post_id) VALUES (2,1);
                INSERT INTO votes (user_id,post_id) VALUES (2,1);
                INSERT INTO post_images (post_id,image_url) VALUES (1,'/old.jpg');
                INSERT INTO tags (name) VALUES ('journey');
                INSERT INTO post_tags (post_id,tag_id) VALUES (1,1);
                INSERT INTO follows (follower_id,following_id) VALUES (2,1)
            """))
            before = snapshot(db)
            assert all(before)
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        with engine.connect() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "1a5ec1408e23"
            assert before == snapshot(db)
            assert db.scalar(text("SELECT count(*) FROM users WHERE NOT is_verified")) == 2
        print("Prior revision to head and repeat passed. History retained, verification defaults false.")
        command.check(cfg)


if __name__ == "__main__":
    rehearse()
