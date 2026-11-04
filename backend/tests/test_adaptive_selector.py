"""Tests pour adaptive_selector — règle 'Toutes matières' (chapitre_id=0)."""
import random
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-pour-tests-uniquement-aaaaaaaaaa")

from services.adaptive_selector import selectionner, selectionner_toutes_matieres


def _q(id: int, matiere_id: int) -> dict:
    return {"id": id, "chapitre_id": 0, "matiere_id": matiere_id,
            "enonce": f"Q{id}", "choix": [], "bonne_reponse": "A",
            "explication": "", "niveau_complexite": 1}


def _pool(spec: dict[int, int]) -> list[dict]:
    """spec = {matiere_id: nb_questions}. IDs auto-incrémentés."""
    pool, ctr = [], 0
    for mid, nb in spec.items():
        for _ in range(nb):
            ctr += 1
            pool.append(_q(ctr, mid))
    return pool


# ── 1. Répartition égale par matière ──────────────────────────────────────────

def test_repartition_egale_simple():
    """3 matières × 10 questions chacune → 3 par matière pour nb_voulu=9."""
    pool = _pool({1: 10, 2: 10, 3: 10})
    result = selectionner_toutes_matieres(pool, {}, nb_voulu=9)
    assert len(result) == 9
    par_mat = {}
    for q in result:
        par_mat[q["matiere_id"]] = par_mat.get(q["matiere_id"], 0) + 1
    assert par_mat == {1: 3, 2: 3, 3: 3}, f"répartition attendue 3/3/3, obtenu {par_mat}"


def test_repartition_egale_non_divisible():
    """3 matières, nb_voulu=10 → 4+3+3 (premières matières reçoivent le reste)."""
    pool = _pool({1: 10, 2: 10, 3: 10})
    result = selectionner_toutes_matieres(pool, {}, nb_voulu=10)
    assert len(result) == 10
    par_mat = {}
    for q in result:
        par_mat[q["matiere_id"]] = par_mat.get(q["matiere_id"], 0) + 1
    totaux = sorted(par_mat.values(), reverse=True)
    # Premier groupe reçoit base+1=4, les autres base=3
    assert totaux[0] == 4 and totaux[1] == 3 and totaux[2] == 3, \
        f"attendu [4,3,3], obtenu {totaux}"


# ── 2. Pondération adaptative à l'intérieur de chaque matière ─────────────────

def test_priorite_jamais_vue():
    """Question jamais vue (poids 10) > questions maîtrisées (poids ~1.9) : tirée plus souvent."""
    random.seed(42)
    pool = _pool({1: 5})
    # Questions 1-4 : vues, taux=0.9, dernier succès il y a longtemps → poids ~1.9
    # Question 5    : jamais vue                                       → poids 10.0
    stats = {i: {"nb_affichee": 10, "nb_correcte": 0.9, "last_correct_at": "2000-01-01T00:00:00"}
             for i in range(1, 5)}
    compteur5 = sum(
        1 for _ in range(200)
        if selectionner_toutes_matieres(pool, stats, nb_voulu=1)[0]["id"] == 5
    )
    # P(q5) théorique ≈ 10 / (10 + 4×1.9) ≈ 57 % — on exige au moins 40 % sur 200 tirages
    assert compteur5 > 80, \
        f"question jamais vue tirée seulement {compteur5}/200 fois (attendu > 80)"


def test_question_mal_maitrisee_prioritaire():
    """Question avec taux_reussite=0 doit être tirée plus souvent que taux=1."""
    random.seed(42)
    pool = _pool({1: 2})
    stats = {
        1: {"nb_affichee": 5, "nb_correcte": 1.0, "last_correct_at": None},
        2: {"nb_affichee": 5, "nb_correcte": 0.0, "last_correct_at": None},
    }
    compteur = {1: 0, 2: 0}
    for _ in range(200):
        r = selectionner(pool, stats, nb_voulu=1)
        compteur[r[0]["id"]] += 1
    # La question mal maîtrisée (id=2) doit représenter au moins 70 % des tirages
    assert compteur[2] > 140, \
        f"question mal maîtrisée trop peu tirée : {compteur}"


# ── 3. Matière avec moins de questions que sa part ────────────────────────────

def test_matiere_manque_questions():
    """Si une matière a 2 questions mais quota=5, on prend toutes les 2."""
    pool = _pool({1: 20, 2: 2})   # matière 2 : seulement 2 questions
    result = selectionner_toutes_matieres(pool, {}, nb_voulu=10)
    par_mat = {}
    for q in result:
        par_mat[q["matiere_id"]] = par_mat.get(q["matiere_id"], 0) + 1
    # Matière 2 ne peut donner que 2 (< quota=5), matière 1 complète jusqu'à 10
    assert par_mat.get(2, 0) == 2, \
        f"matière 2 devrait contribuer exactement 2, obtenu {par_mat.get(2,0)}"
    assert len(result) <= 10


def test_pool_vide():
    """Pool vide → liste vide sans erreur."""
    assert selectionner_toutes_matieres([], {}, nb_voulu=5) == []


def test_nb_voulu_superieur_pool():
    """nb_voulu > taille du pool → retourne tout le pool, sans erreur."""
    pool = _pool({1: 3, 2: 3})
    result = selectionner_toutes_matieres(pool, {}, nb_voulu=100)
    assert len(result) == 6
