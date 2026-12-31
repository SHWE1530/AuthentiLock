import threading
from app import create_app
from app.extensions import db
from app.models.user import User


def test_idempotent_db_initialization_preserves_existing_data(tmp_path, monkeypatch):
    db_file = tmp_path / "concurrent_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    app1 = create_app("production")
    with app1.app_context():
        u = User(email="persist@test.local", full_name="Persist User", role="CUSTOMER")
        u.set_password("StrongPass@1")
        db.session.add(u)
        db.session.commit()

    # Second initialization (simulating another worker) must not fail or drop data
    errors = []

    def _boot():
        try:
            app2 = create_app("production")
            with app2.app_context():
                assert User.query.filter_by(email="persist@test.local").first() is not None
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_boot) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
