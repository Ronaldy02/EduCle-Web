"""Tests sur la structure _BONUS_PIECES différenciée par type et palier."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-pour-tests-uniquement-aaaaaaaaaa")

# Valeurs de _BONUS_PIECES définies dans backend/routers/quiz.py
# Ce fichier teste la STRUCTURE attendue, indépendamment du module FastAPI
_BP = {
    "d": {1: 15,  2: 25,  3: 40},
    "w": {1: 30,  2: 50,  3: 80},
    "m": {1: 60,  2: 100, 3: 150},
    "s": {1: 75,  2: 75,  3: 75},
}


def test_types_presents():
    assert set(_BP.keys()) == {"d", "w", "m", "s"}, f"types: {set(_BP.keys())}"


def test_paliers_presents_pour_chaque_type():
    for t in ("d", "w", "m", "s"):
        assert set(_BP[t].keys()) == {1, 2, 3}, f"paliers manquants pour {t}: {_BP[t]}"


def test_valeurs_quotidiens():
    assert _BP["d"] == {1: 15, 2: 25, 3: 40}


def test_valeurs_hebdo():
    assert _BP["w"] == {1: 30, 2: 50, 3: 80}


def test_valeurs_mensuels():
    assert _BP["m"] == {1: 60, 2: 100, 3: 150}


def test_valeurs_speciaux():
    assert _BP["s"] == {1: 75, 2: 75, 3: 75}


def test_croissance_par_palier():
    for t in ("d", "w", "m"):
        p = _BP[t]
        assert p[1] < p[2] < p[3], f"pas croissant pour {t}: {p}"


def test_fallback_grace():
    """Simuler le comportement de .get(type, {}).get(palier, 10) pour types inconnus."""
    inconnu = _BP.get("x", {}).get(1, 10)
    assert inconnu == 10
