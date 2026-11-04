"""Endpoint principal du quiz : démarrer, répondre, terminer.

Flux (la partie est tenue par le serveur, le client ne connaît jamais la réponse d'avance) :
  POST /quiz/demarrer  → crée une partie, retourne son id et les questions (sans réponses)
  POST /quiz/repondre  → corrige une réponse de la partie, retourne bonne réponse + explication
  POST /quiz/bonus     → débite le coût d'un bonus ; élimination / 50-50 calculés ici
  POST /quiz/terminer  → calcule le score à partir des réponses enregistrées (une seule fois)
                         → met à jour XP/pièces/stats, retourne ResultatQuizSchema
"""
import re
import random
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select, update, delete
from sqlalchemy.orm.attributes import flag_modified

from database import get_db
from models import Matiere, Chapitre, Question, StatistiqueQuestion
from models.defi import Defi, DefiProgres
from models.realisation import Realisation
from models.defi import RealisationProgres
from routers.defis import (
    _ids_quotidiens_pour, _ids_hebdo_pour, _ids_mensuels_pour,
    _ids_speciaux_pour, _periode_jour, _periode_hebdo, _periode_mensuel,
)

_TZ_HAITI = ZoneInfo("America/Port-au-Prince")
from models.user import User
from models.score import Score
from models.securite import Partie
from schemas.question import QuestionQuizSchema
from schemas.quiz import (
    DemarrerQuizRequest, DemarrerQuizResponse, ResultatQuizSchema, QuestionResultatSchema,
    UtiliserBonusRequest, UtiliserBonusResponse,
    RepondreRequest, RepondreResponse, TerminerQuizRequest,
    DemarrerDefiRequest,
)
from services.adaptive_selector import selectionner, selectionner_toutes_matieres
from services import limiteur
from services.niveau import (
    calculer_xp_question,
    calculer_pieces_question,
    niveau_depuis_xp,
)
from dependencies.auth import get_current_user

router = APIRouter(prefix="/quiz", tags=["Quiz"])


def _get_stats(db: Session, question_ids: list[int], user_id: int) -> dict[int, dict]:
    rows = db.scalars(
        select(StatistiqueQuestion).where(
            StatistiqueQuestion.question_id.in_(question_ids),
            StatistiqueQuestion.user_id == user_id,
        )
    ).all()
    return {
        r.question_id: {
            "nb_affichee": r.nb_affichee,
            "nb_correcte": r.nb_correcte,
            "last_correct_at": r.last_correct_at,
        }
        for r in rows
    }


def _capitale_key(q: dict) -> str | None:
    """Retourne la capitale associée à la question, clé de déduplication inter-types."""
    if q["enonce"].startswith("Quelle est la capitale de "):
        return q["bonne_reponse"]
    m = re.match(r"Quel pays a pour capitale (.+) \?$", q["enonce"])
    if m:
        return m.group(1)
    return None


def _dedup_pool(pool: list[dict]) -> list[dict]:
    """Pour chaque capitale, garde une seule question (type 1 ou 2) choisie au hasard."""
    by_key: dict[str, list[dict]] = {}
    no_key: list[dict] = []
    for q in pool:
        key = _capitale_key(q)
        if key:
            by_key.setdefault(key, []).append(q)
        else:
            no_key.append(q)
    result = no_key[:]
    for qs in by_key.values():
        result.append(random.choice(qs))
    return result


def _questions_du_chapitre(db: Session, chapitre_id: int) -> list[Question]:
    # Pas de cas spécial pour -1 : il désignait aussi « toutes les matières »,
    # ce qui rendait la matière n°1 injouable en « Tous les chapitres ».
    if chapitre_id == 0:
        # 0 = toutes les questions, toutes matières confondues
        return db.scalars(select(Question)).all()
    if chapitre_id < 0:
        # ID négatif = toutes les questions de la matière abs(chapitre_id)
        matiere_id = abs(chapitre_id)
        return db.scalars(
            select(Question)
            .join(Chapitre, Question.chapitre_id == Chapitre.id)
            .where(Chapitre.matiere_id == matiere_id)
        ).all()
    return db.scalars(
        select(Question).where(Question.chapitre_id == chapitre_id)
    ).all()


def _matiere_de(db: Session, chapitre_id: int) -> int | None:
    """Matière d'une partie, déduite côté serveur (-N = toute la matière N, 0 = toutes)."""
    if chapitre_id == 0:
        return None
    if chapitre_id < 0:
        return abs(chapitre_id)
    chap = db.get(Chapitre, chapitre_id)
    return chap.matiere_id if chap else None


# Une partie non terminée après ce délai ne rapporte plus rien
_DUREE_MAX_PARTIE = timedelta(hours=3)


def _partie_ouverte(db: Session, partie_id: int, user: User, verrou: bool = True) -> Partie:
    """Partie de l'utilisateur, encore en cours (verrouillée pour éviter deux réponses simultanées)."""
    stmt = select(Partie).where(Partie.id == partie_id, Partie.user_id == user.id)
    if verrou:
        stmt = stmt.with_for_update()
    partie = db.scalar(stmt)
    if partie is None:
        raise HTTPException(status_code=404, detail="Partie introuvable")
    if partie.terminee:
        raise HTTPException(status_code=409, detail="Partie déjà terminée")
    if datetime.now(timezone.utc) - partie.created_at > _DUREE_MAX_PARTIE:
        raise HTTPException(status_code=410, detail="Partie expirée")
    return partie


@router.post("/demarrer", response_model=DemarrerQuizResponse)
def demarrer_quiz(
    body: DemarrerQuizRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Sélectionne les questions du quiz de façon adaptative."""
    limiteur.limiter(db, f"quiz:user:{current_user.id}", 120, timedelta(hours=1))
    if random.random() < 0.02:
        # Les parties ne servent plus une fois terminées ou expirées
        db.execute(delete(Partie).where(Partie.created_at < datetime.now(timezone.utc) - timedelta(days=2)))
    questions_orm = _questions_du_chapitre(db, body.chapitre_id)
    if not questions_orm:
        raise HTTPException(status_code=404, detail="Aucune question pour ce chapitre")

    pool = []
    for q in questions_orm:
        choix = list(q.choix)
        random.shuffle(choix)
        item: dict = {
            "id": q.id,
            "chapitre_id": q.chapitre_id,
            "enonce": q.enonce,
            "choix": choix,
            "bonne_reponse": q.bonne_reponse,
            "explication": q.explication,
            "niveau_complexite": q.niveau_complexite,
        }
        if body.chapitre_id == 0:
            item["matiere_id"] = q.chapitre.matiere_id
        pool.append(item)

    pool = _dedup_pool(pool)
    stats = _get_stats(db, [q["id"] for q in pool], current_user.id)
    if body.chapitre_id == 0:
        selected = selectionner_toutes_matieres(pool=pool, stats=stats, nb_voulu=body.nb_questions)
    else:
        selected = selectionner(pool=pool, stats=stats, nb_voulu=body.nb_questions)
    # Même calcul que /terminer : le front peut afficher le vrai gain de chaque question
    for q in selected:
        maitrise = stats.get(q["id"], {}).get("nb_correcte", 0.0)
        q["xp"]     = calculer_xp_question(maitrise, body.mode_nom)
        q["pieces"] = calculer_pieces_question(True, body.mode_nom)

    partie = Partie(
        user_id=current_user.id,
        mode_nom=body.mode_nom,
        chapitre_id=body.chapitre_id,
        matiere_id=_matiere_de(db, body.chapitre_id),
        question_ids=[q["id"] for q in selected],
        reponses=[],
    )
    db.add(partie)
    db.commit()
    return DemarrerQuizResponse(
        partie_id=partie.id,
        questions=[QuestionQuizSchema(**q) for q in selected],
    )


# Coût des bonus en pièces (affiché tel quel dans le quiz)
COUT_BONUS = {"elimination": 50, "cinqCinq": 100, "remplacer": 75, "plusTemps": 150}


@router.post("/bonus", response_model=UtiliserBonusResponse)
def utiliser_bonus(
    body: UtiliserBonusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Débite le coût d'un bonus. Refusé (400) si le solde est insuffisant."""
    cout = COUT_BONUS[body.type]
    partie = _partie_ouverte(db, body.partie_id, current_user)

    elimines: list[str] = []
    if body.type in ("elimination", "cinqCinq"):
        if body.question_id not in partie.question_ids:
            raise HTTPException(status_code=422, detail="Question hors de la partie")
        if any(r["question_id"] == body.question_id for r in partie.reponses):
            raise HTTPException(status_code=409, detail="Question déjà répondue")
        q = db.get(Question, body.question_id)
        mauvais_visibles = [c for c in q.choix if c != q.bonne_reponse and c not in body.deja_elimines]
        if body.type == "elimination" and mauvais_visibles:
            elimines = [random.choice(mauvais_visibles)]
        elif body.type == "cinqCinq" and len(mauvais_visibles) > 1:
            garder = random.choice(mauvais_visibles)
            elimines = [c for c in mauvais_visibles if c != garder]
        if not elimines:
            raise HTTPException(status_code=422, detail="Ce bonus ne changerait rien ici")

    # Débit atomique : ne passe que si le solde couvre le coût
    res = db.execute(
        update(User)
        .where(User.id == current_user.id, User.pieces_total >= cout)
        .values(pieces_total=User.pieces_total - cout)
    )
    if res.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=400, detail="Pièces insuffisantes")
    db.commit()
    db.refresh(current_user)
    return UtiliserBonusResponse(cout=cout, pieces_total=current_user.pieces_total, elimines=elimines)


@router.post("/repondre", response_model=RepondreResponse)
def repondre(
    body: RepondreRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Corrige une réponse. Chaque question de la partie ne peut être répondue qu'une fois."""
    partie = _partie_ouverte(db, body.partie_id, current_user)
    if body.question_id not in partie.question_ids:
        raise HTTPException(status_code=422, detail="Question hors de la partie")
    if any(r["question_id"] == body.question_id for r in partie.reponses):
        raise HTTPException(status_code=409, detail="Question déjà répondue")

    q = db.get(Question, body.question_id)
    partie.reponses = [*partie.reponses, {"question_id": q.id, "reponse": body.reponse}]
    flag_modified(partie, "reponses")
    db.commit()
    return RepondreResponse(
        correcte=body.reponse.strip() == q.bonne_reponse.strip(),
        bonne_reponse=q.bonne_reponse,
        explication=q.explication,
    )


_PALIERS_SERIE = {5: 5, 10: 10, 15: 18, 20: 25}


def _calculer_bonus_serie(correctes: list[bool], mode_nom: str) -> tuple[int, int]:
    """Retourne (pièces_bonus, série_max). Uniquement pour Rush et Révision."""
    if mode_nom == "Bombardement":
        return 0, 0
    serie = 0
    serie_max = 0
    paliers_atteints: set[int] = set()
    bonus_total = 0
    for c in correctes:
        if c:
            serie += 1
            serie_max = max(serie_max, serie)
            for palier, bonus in _PALIERS_SERIE.items():
                if serie >= palier and palier not in paliers_atteints:
                    paliers_atteints.add(palier)
                    bonus_total += bonus
        else:
            serie = 0
            paliers_atteints.clear()
    return bonus_total, serie_max


@router.post("/terminer", response_model=ResultatQuizSchema)
def terminer_quiz(
    body: TerminerQuizRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Corrige les réponses enregistrées de la partie, met à jour les stats et retourne le résultat."""
    partie = _partie_ouverte(db, body.partie_id, current_user)
    partie.terminee = True
    mode_nom = partie.mode_nom
    matiere_id = partie.matiere_id
    reponses = partie.reponses   # une entrée par question, dans l'ordre des réponses
    question_ids = [r["question_id"] for r in reponses]
    questions_orm = db.scalars(
        select(Question).where(Question.id.in_(question_ids))
    ).all()
    questions_map = {q.id: q for q in questions_orm}

    # Une seule requête pour toutes les stats (au lieu d'un db.get par question)
    stat_rows = {
        r.question_id: r
        for r in db.scalars(
            select(StatistiqueQuestion).where(
                StatistiqueQuestion.question_id.in_(question_ids),
                StatistiqueQuestion.user_id == current_user.id,
            )
        ).all()
    }
    now_iso = datetime.now().isoformat(timespec="seconds")

    xp_total_gagne = 0
    pieces_totales_gagnees = 0
    resultats: list[QuestionResultatSchema] = []

    for rep in reponses:
        q = questions_map.get(rep["question_id"])
        if not q:
            continue

        correcte = rep["reponse"].strip() == q.bonne_reponse.strip()
        stat_orm = stat_rows.get(q.id)
        maitrise = stat_orm.nb_correcte if stat_orm else 0.0

        xp = calculer_xp_question(maitrise, mode_nom) if correcte else 0
        pieces = calculer_pieces_question(correcte, mode_nom)
        xp_total_gagne += xp
        pieces_totales_gagnees += pieces

        resultats.append(QuestionResultatSchema(
            question_id=q.id,
            enonce=q.enonce,
            choix=q.choix,
            bonne_reponse=q.bonne_reponse,
            explication=q.explication,
            reponse_donnee=rep["reponse"],
            correcte=correcte,
            xp_gagne=xp,
        ))

        # ── Mise à jour des statistiques adaptatives (par utilisateur) ───────
        if stat_orm is None:
            stat_orm = StatistiqueQuestion(
                user_id=current_user.id, question_id=q.id,
                nb_affichee=0, nb_correcte=0.0,
            )
            db.add(stat_orm)
            stat_rows[q.id] = stat_orm

        nb = stat_orm.nb_affichee + 1
        # Taux de réussite glissant (moyenne mobile)
        nouveau_taux = (stat_orm.nb_correcte * stat_orm.nb_affichee + (1.0 if correcte else 0.0)) / nb
        stat_orm.nb_affichee = nb
        stat_orm.nb_correcte = nouveau_taux
        if correcte:
            stat_orm.last_correct_at = now_iso

    # ── Bonus de série ────────────────────────────────────────────────────────
    ordre_correctes = [r.correcte for r in resultats]
    serie_bonus, serie_max = _calculer_bonus_serie(ordre_correctes, mode_nom)
    pieces_totales_gagnees += serie_bonus

    # ── Mise à jour XP / pièces utilisateur ──────────────────────────────────
    niveau_avant = niveau_depuis_xp(current_user.xp_total)
    current_user.xp_total += xp_total_gagne
    current_user.pieces_total += pieces_totales_gagnees
    niveau_apres = niveau_depuis_xp(current_user.xp_total)

    # ── Enregistrement du score ───────────────────────────────────────────────
    score_val = sum(1 for r in resultats if r.correcte)
    db.add(Score(
        user_id=current_user.id,
        matiere_id=matiere_id,
        score=score_val,
        nb_correctes=score_val,
        nb_total=len(resultats),
        mode_nom=mode_nom,
        date=now_iso,
    ))

    # ── Mise à jour des défis actifs ──────────────────────────────────────────
    today = datetime.now(_TZ_HAITI).date()
    is_perfect = (score_val == len(resultats) and len(resultats) > 0)
    now_hour = datetime.now(_TZ_HAITI).hour

    all_special_defis = db.scalars(select(Defi).where(Defi.type == "s")).all()
    all_defi_ids = (
        _ids_quotidiens_pour(today)
        + _ids_hebdo_pour(today)
        + _ids_mensuels_pour(today)
        + _ids_speciaux_pour(today, all_special_defis)
    )
    defis_actifs = db.scalars(select(Defi).where(Defi.id.in_(all_defi_ids))).all()

    periode_quotidien   = _periode_jour(today)
    periode_hebdo_val   = _periode_hebdo(today)
    periode_mensuel_val = _periode_mensuel(today)
    _dp_rows = db.scalars(
        select(DefiProgres).where(
            DefiProgres.user_id == current_user.id,
            DefiProgres.defi_id.in_(all_defi_ids),
            DefiProgres.periode.in_([periode_quotidien, periode_hebdo_val, periode_mensuel_val]),
        )
    ).all()
    defi_progres_map = {(r.defi_id, r.periode): r for r in _dp_rows}

    _BONUS_XP    = {1: 20, 2: 50, 3: 100}
    _BONUS_PIECES = {
        "d": {1: 15,  2: 25,  3: 40},
        "w": {1: 30,  2: 50,  3: 80},
        "m": {1: 60,  2: 100, 3: 150},
        "s": {1: 75,  2: 75,  3: 75},
    }
    xp_bonus_defis     = 0
    pieces_bonus_defis = 0
    defis_completes: list[str] = []

    for defi in defis_actifs:
        filtres = defi.filtres_dict

        # Vérifier les filtres avant de calculer le delta
        if "h" in filtres and now_hour >= int(filtres["h"]):
            continue  # filtre heure dépassée
        if "md" in filtres:
            mode_filtre = filtres["md"]
            if mode_filtre == "rev" and mode_nom != "Révision":
                continue

        m = defi.metrique
        delta = 0
        if m == "ans":
            delta = len(resultats)
        elif m == "game":
            delta = 1
        elif m == "perf":
            delta = 1 if is_perfect else 0
        elif m == "xp":
            delta = xp_total_gagne
        elif m == "subj":
            delta = 1 if matiere_id else 0
        elif m == "expl" and mode_nom == "Révision":
            delta = len(resultats)
        # strk, card, dact, mast, dd, fast — gérés ailleurs

        if m == "strk":
            # Streak : on veut max(progres_actuel, serie_max), pas une addition
            # On calcule le delta comme l'écart à combler
            pass  # handled below

        if delta <= 0 and m != "strk":
            continue

        if defi.type == "d":
            periode = periode_quotidien
        elif defi.type == "w":
            periode = periode_hebdo_val
        elif defi.type == "m":
            periode = periode_mensuel_val
        else:
            periode = periode_quotidien

        row = defi_progres_map.get((defi.id, periode))

        was_complete = bool(row.complete) if row else False
        if was_complete:
            continue

        if m == "strk":
            current_progres = row.progres if row else 0
            delta = max(0, min(serie_max, defi.cible) - current_progres)
            if delta <= 0:
                continue

        if row is None:
            new_progres = min(delta, defi.cible)
            row = DefiProgres(
                user_id=current_user.id, defi_id=defi.id, periode=periode,
                progres=new_progres, complete=1 if new_progres >= defi.cible else 0,
            )
            db.add(row)
        else:
            row.progres = min(row.progres + delta, defi.cible)
            row.complete = 1 if row.progres >= defi.cible else 0

        if row.complete and not was_complete:
            defis_completes.append(defi.id)
            bonus_xp     = _BONUS_XP.get(defi.palier, 20)
            bonus_pieces = _BONUS_PIECES.get(defi.type, {}).get(defi.palier, 10)
            xp_bonus_defis     += bonus_xp
            pieces_bonus_defis += bonus_pieces
            current_user.xp_total     += bonus_xp
            current_user.pieces_total += bonus_pieces

    # ── Mise à jour des réalisations ─────────────────────────────────────────
    realisations_all = db.scalars(select(Realisation)).all()
    progres_rows = db.scalars(
        select(RealisationProgres).where(RealisationProgres.user_id == current_user.id)
    ).all()
    progres_real_map = {r.realisation_id: r for r in progres_rows}

    realisations_debloquees: list[str] = []

    for real in realisations_all:
        p = progres_real_map.get(real.id)
        if p and p.debloquee:
            continue  # déjà débloquée

        cible = real.cible or real.objectif or 1
        m = real.metrique
        if not m:
            continue

        delta = 0
        if m == "ans":
            delta = len(resultats)
        elif m == "game":
            delta = 1
        elif m == "perf":
            delta = 1 if is_perfect else 0
        elif m == "xp":
            delta = xp_total_gagne
        elif m == "subj":
            delta = 1 if matiere_id else 0
        elif m == "expl" and mode_nom == "Révision":
            delta = len(resultats)
        # strk : max glissant, pas addition
        # card, dact, mast, dc, fast, profile, ok — gérés hors quiz

        if m == "strk":
            current = p.progres if p else 0
            delta = max(0, min(serie_max, cible) - current)

        if delta <= 0:
            continue

        was_debloque = False
        if p is None:
            new_progres = min(delta, cible)
            debloque = new_progres >= cible
            p = RealisationProgres(
                user_id=current_user.id, realisation_id=real.id,
                progres=new_progres, debloquee=1 if debloque else 0,
                debloque_le=now_iso if debloque else None,
            )
            db.add(p)
            progres_real_map[real.id] = p
        else:
            p.progres = min(p.progres + delta, cible)
            debloque = p.progres >= cible
            if debloque:
                p.debloquee = 1
                p.debloque_le = now_iso

        if debloque and not was_debloque:
            realisations_debloquees.append(real.id)
            current_user.pieces_total += (real.recompense_pieces or 0)
            pieces_bonus_defis += (real.recompense_pieces or 0)

    db.commit()

    return ResultatQuizSchema(
        score=score_val,
        total=len(resultats),
        mode_nom=mode_nom,
        questions=resultats,
        xp_gagne=xp_total_gagne,
        pieces_gagnees=pieces_totales_gagnees,
        serie_bonus=serie_bonus,
        serie_max=serie_max,
        defis_completes=defis_completes,
        realisations_debloquees=realisations_debloquees,
        xp_bonus_defis=xp_bonus_defis,
        pieces_bonus_defis=pieces_bonus_defis,
        xp_total=current_user.xp_total,
        pieces_total=current_user.pieces_total,
        niveau_avant=niveau_avant,
        niveau_apres=niveau_apres,
    )


@router.post("/demarrer-defi", response_model=DemarrerQuizResponse)
def demarrer_defi(
    body: DemarrerDefiRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lance un quiz pour un défi spécial actif aujourd'hui (fuseau Haïti)."""
    defi = db.get(Defi, body.defi_id)
    if defi is None or defi.type != "s":
        raise HTTPException(status_code=404, detail="Défi spécial introuvable")

    today = datetime.now(_TZ_HAITI).date()
    all_special = db.scalars(select(Defi).where(Defi.type == "s")).all()
    if body.defi_id not in _ids_speciaux_pour(today, all_special):
        raise HTTPException(status_code=403, detail="Ce défi n'est pas actif aujourd'hui")

    import json as _json
    filtres = _json.loads(defi.filtres) if defi.filtres else {}
    mat = filtres.get("mat", 0)

    if isinstance(mat, list):
        questions_orm = []
        for mid in mat:
            questions_orm.extend(_questions_du_chapitre(db, -mid) if mid > 0 else _questions_du_chapitre(db, 0))
        # dédoublonnage par id
        seen: set[int] = set()
        questions_orm = [q for q in questions_orm if not (q.id in seen or seen.add(q.id))]
        chapitre_id_partie = 0
    elif mat == 0:
        questions_orm = _questions_du_chapitre(db, 0)
        chapitre_id_partie = 0
    else:
        questions_orm = _questions_du_chapitre(db, -mat)
        chapitre_id_partie = -mat

    if len(questions_orm) < 10:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Contenu insuffisant pour ce défi",
                "defi_id": body.defi_id,
                "nb_questions_dispo": len(questions_orm),
            },
        )

    pool = []
    for q in questions_orm:
        choix = list(q.choix)
        random.shuffle(choix)
        item: dict = {
            "id": q.id,
            "chapitre_id": q.chapitre_id,
            "enonce": q.enonce,
            "choix": choix,
            "bonne_reponse": q.bonne_reponse,
            "explication": q.explication,
            "niveau_complexite": q.niveau_complexite,
        }
        if chapitre_id_partie == 0:
            item["matiere_id"] = q.chapitre.matiere_id
        pool.append(item)

    pool = _dedup_pool(pool)
    stats = _get_stats(db, [q["id"] for q in pool], current_user.id)
    if chapitre_id_partie == 0:
        selected = selectionner_toutes_matieres(pool=pool, stats=stats, nb_voulu=body.nb_questions)
    else:
        selected = selectionner(pool=pool, stats=stats, nb_voulu=body.nb_questions)

    for q in selected:
        maitrise = stats.get(q["id"], {}).get("nb_correcte", 0.0)
        q["xp"]     = calculer_xp_question(maitrise, body.mode_nom)
        q["pieces"] = calculer_pieces_question(True, body.mode_nom)

    partie = Partie(
        user_id=current_user.id,
        mode_nom=body.mode_nom,
        chapitre_id=chapitre_id_partie,
        matiere_id=_matiere_de(db, chapitre_id_partie),
        question_ids=[q["id"] for q in selected],
        reponses=[],
    )
    db.add(partie)
    db.commit()
    return DemarrerQuizResponse(
        partie_id=partie.id,
        questions=[QuestionQuizSchema(**q) for q in selected],
    )
