"""Fixtures pytest partagées — base de test SQLite in-memory, jamais la production."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Variables d'environnement minimales pour instancier les modules backend en test
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-pour-tests-uniquement-aaaaaaaaaa")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database import Base

TEST_DB_URL = "sqlite:///:memory:"


@pytest.fixture(scope="function")
def db():
    engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
