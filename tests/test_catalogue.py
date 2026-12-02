"""Base de données et moteur de recommandation."""

import pytest

from beauty_agent.config import DatabaseConfig
from beauty_agent.diagnostic import Diagnosis, Finding, SkinDiagnosticSystem
from beauty_agent.recommendation import ROUTINE_STEPS, WEIGHTS, ProductRecommendationEngine


def diagnose(*responses):
    return SkinDiagnosticSystem().diagnose(list(responses))


def test_demo_catalogue_is_loaded(db):
    assert len(db.get_skin_types()) == 7
    assert len(db.get_skin_problems()) == 5
    product = next(p for p in db.get_products() if p["name"] == "Sérum Hydratant Intense")
    assert product["price"] == 29.99
    assert product["bio_certified"] is True
    assert product["skin_problems"] == ["Sécheresse"]
    assert [i["name"] for i in product["ingredients"]] == ["Acide Hyaluronique"]


def test_reset_does_not_duplicate_data(db):
    before = len(db.get_products())
    db.initialize(reset=True)
    assert len(db.get_products()) == before


def test_care_tips_match_type_or_problem(db):
    titles = [tip["title"] for tip in db.get_care_tips("Peau Sensible", ["Rougeurs"])]
    assert titles == ["Introduire un produit à la fois", "Apaiser les rougeurs"]
    assert db.get_care_tips(None, []) == []


def test_unknown_engine_is_refused():
    with pytest.raises(ValueError, match="DB_ENGINE"):
        DatabaseConfig(engine="oracle")


def test_password_is_never_displayed():
    assert "secret" not in repr(DatabaseConfig(engine="mysql", password="secret"))


def test_weights_add_up_to_one():
    assert sum(WEIGHTS.values()) == pytest.approx(1)


def test_best_product_matches_dry_skin(db):
    products = ProductRecommendationEngine(db).recommend(diagnose("Peau sèche, elle tiraille, j'ai des squames"))
    assert "Peau Sèche" in products[0]["skin_types"]
    assert "Sécheresse" in products[0]["skin_problems"]
    scores = [p["score"] for p in products]
    assert scores == sorted(scores, reverse=True)
    assert all(0 <= score <= 1 for score in scores)


def test_every_skin_type_gets_a_cleanser_a_moisturiser_and_protection(db):
    engine = ProductRecommendationEngine(db)
    for skin_type in db.get_skin_types():
        routine = engine.routine(Diagnosis(Finding(skin_type["name"], 1.0)))
        assert {"nettoyant", "hydratant", "protection"} <= set(routine), skin_type["name"]
        assert list(routine) == [step for step in ROUTINE_STEPS if step in routine]


def test_nothing_is_recommended_without_a_profile(db):
    engine = ProductRecommendationEngine(db)
    assert engine.recommend(Diagnosis()) == []
    assert engine.routine(Diagnosis()) == {}


def test_explanation_only_mentions_relevant_problems(db):
    engine = ProductRecommendationEngine(db)
    diagnosis = diagnose("Peau sèche et quelques boutons")
    product = next(p for p in engine.recommend(diagnosis) if p["name"] == "Sérum Hydratant Intense")
    text = engine.explain(product, diagnosis)
    assert "Cible : sécheresse." in text
    assert "acné" not in text
