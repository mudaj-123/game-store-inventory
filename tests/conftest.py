import os
import tempfile
from pathlib import Path

_test_dir = Path(tempfile.mkdtemp(prefix="inventory-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_test_dir / 'test_inventory.db'}"
os.environ["AUTO_IMPORT_LOCAL_CATALOG"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402


@pytest.fixture(autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.add(User(username="admin", password_hash=hash_password("password123"), role=Role.ADMIN))
        db.commit()
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def client():
    with TestClient(app) as client:
        response = client.post("/api/auth/login", json={"username": "admin", "password": "password123"})
        assert response.status_code == 200
        yield client
