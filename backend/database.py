"""Connexion SQLAlchemy à PostgreSQL.

Une session est créée par requête HTTP via la dépendance `get_db`.
"""
import ssl

# Vercel bundle scramp < 1.4.4 qui n'a pas make_channel_binding.
# pg8000 >= 1.21 l'appelle systématiquement en mode SSL.
# On ajoute un shim qui retourne None pour désactiver le channel binding
# (compatible avec SCRAM-SHA-256 standard, sans -PLUS).
import scramp as _scramp
if not hasattr(_scramp, 'make_channel_binding'):
    _scramp.make_channel_binding = lambda _cb_type, _ssl_sock: None

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from typing import Generator

from config import settings


def _url_pg8000(url: str) -> str:
    """Force le pilote pg8000 (seul installé) quelle que soit l'URL collée depuis Supabase.

    "postgresql://" ou "postgres://" ferait chercher psycopg2 et planterait au démarrage ;
    pg8000 refuse aussi le paramètre ?sslmode=.
    """
    for prefixe in ("postgresql://", "postgres://"):
        if url.startswith(prefixe):
            url = "postgresql+pg8000://" + url[len(prefixe):]
    base, _, query = url.partition("?")
    params = [p for p in query.split("&") if p and not p.startswith("sslmode=")]
    return base + ("?" + "&".join(params) if params else "")


# pg8000 ne lit pas sslmode= dans l'URL — SSL doit être passé via connect_args.
# Le pooler Supabase (pgBouncer) utilise un certificat auto-signé ; on active SSL
# sans vérification du certificat (pratique standard pour pg8000+Supabase).
_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE
engine = create_engine(
    _url_pg8000(settings.database_url),
    connect_args={"ssl_context": _ssl_ctx},
)

# Force UTF-8 sur chaque connexion pg8000 : pgBouncer ne garantit pas la négociation
# de l'encodage au démarrage, ce qui cause des mojibake (é → Ã©) sur les accents.
@event.listens_for(engine, "connect")
def _set_utf8(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("SET client_encoding TO 'UTF8'")
    cursor.close()

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    """Dépendance FastAPI : fournit une session DB et la ferme après la requête."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
