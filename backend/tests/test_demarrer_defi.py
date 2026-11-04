"""Tests pour POST /quiz/demarrer-defi — base de test SQLite in-memory."""
import json
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-pour-tests-uniquement-aaaaaaaaaa")

import pytest
from unittest.mock import patch, MagicMock
from datetime import date
from fastapi import HTTPException

from models.defi import Defi
from routers.quiz import demarrer_defi
from schemas.quiz import DemarrerDefiRequest


def _make_defi(
    id: str, type: str = "s", palier: int = 1, cible: int = 10,
    filtres: dict | None = None, date_spe: str | None = None,
) -> Defi:
    d = Defi()
    d.id = id
    d.type = type
    d.palier = palier
    d.nom = f"Défi {id}"
    d.description = "desc"
    d.metrique = "ans"
    d.cible = cible
    d.filtres = json.dumps(filtres) if filtres else None
    d.date_spe = date_spe
    return d


def _mock_user():
    u = MagicMock()
    u.id = 1
    u.pieces_total = 500
    return u


def _make_questions(n: int, chapitre_id: int = 1, matiere_id: int = 25):
    qs = []
    for i in range(1, n + 1):
        q = MagicMock()
        q.id = i
        q.chapitre_id = chapitre_id
        q.enonce = f"Question {i} ?"
        q.choix = ["A", "B", "C", "D"]
        q.bonne_reponse = "A"
        q.explication = "expl"
        q.niveau_complexite = 1
        q.chapitre = MagicMock()
        q.chapitre.matiere_id = matiere_id
        qs.append(q)
    return qs


def _db_with_defi(defi: Defi, questions, all_special: list[Defi] | None = None):
    db = MagicMock()
    db.get.return_value = defi
    db.scalars.return_value.all.side_effect = [
        all_special if all_special is not None else [defi],
        questions,
    ]
    db.scalar.return_value = None
    db.add = MagicMock()
    db.commit = MagicMock()
    return db


# ── Tests ────────────────────────────────────────────────────────────────────

def test_defi_inexistant():
    db = MagicMock()
    db.get.return_value = None
    body = DemarrerDefiRequest(defi_id="S99", mode_nom="Révision")
    with pytest.raises(HTTPException) as exc:
        demarrer_defi(body, db=db, current_user=_mock_user())
    assert exc.value.status_code == 404


def test_defi_type_non_special():
    defi = _make_defi("D01", type="d")
    db = MagicMock()
    db.get.return_value = defi
    body = DemarrerDefiRequest(defi_id="D01", mode_nom="Révision")
    with pytest.raises(HTTPException) as exc:
        demarrer_defi(body, db=db, current_user=_mock_user())
    assert exc.value.status_code == 404


def test_defi_pas_actif_aujourd_hui():
    defi = _make_defi("S01", type="s", filtres={"mat": 25}, date_spe="01-01")
    db = MagicMock()
    db.get.return_value = defi
    db.scalars.return_value.all.return_value = [defi]
    body = DemarrerDefiRequest(defi_id="S01", mode_nom="Révision")
    with patch("routers.quiz._ids_speciaux_pour", return_value=[]):
        with pytest.raises(HTTPException) as exc:
            demarrer_defi(body, db=db, current_user=_mock_user())
    assert exc.value.status_code == 403


def test_pool_insuffisant():
    defi = _make_defi("S05", type="s", filtres={"mat": 25}, date_spe="03-20")
    questions = _make_questions(5)  # < 10
    db = MagicMock()
    db.get.return_value = defi
    db.scalars.return_value.all.side_effect = [[defi], questions]
    body = DemarrerDefiRequest(defi_id="S05", mode_nom="Révision")
    with patch("routers.quiz._ids_speciaux_pour", return_value=["S05"]):
        with patch("routers.quiz._questions_du_chapitre", return_value=questions):
            with pytest.raises(HTTPException) as exc:
                demarrer_defi(body, db=db, current_user=_mock_user())
    assert exc.value.status_code == 422
    assert exc.value.detail["nb_questions_dispo"] == 5


def test_nb_questions_invalide():
    with pytest.raises(ValueError):
        DemarrerDefiRequest(defi_id="S05", mode_nom="Révision", nb_questions=15)


def test_mode_invalide_pydantic():
    """Pydantic rejette tout mode non dans ModeNom, y compris 'Cartes mentales'."""
    with pytest.raises(Exception):
        DemarrerDefiRequest(defi_id="S05", mode_nom="Cartes mentales")
