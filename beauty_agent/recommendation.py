"""Moteur de recommandation : note chaque produit selon plusieurs critères pondérés."""

from dataclasses import dataclass
from itertools import product as combinations

from .database import BeautyDatabase
from .diagnostic import Diagnosis

WEIGHTS = {
    "skin_type": 0.4,
    "skin_problems": 0.3,
    "bio_certified": 0.1,
    "price": 0.1,
    "ingredient_safety": 0.1,
}
MAX_PRICE = 100.0  # au-delà, le critère du prix vaut 0

# Importance de chaque problème selon le type de peau (0 à 1). Valeur neutre : 0,5.
COMPATIBILITY = {
    "Peau Sèche": {"Sécheresse": 1.0, "Rides et Ridules": 0.8, "Rougeurs": 0.6, "Acné": 0.2, "Pores Dilatés": 0.1},
    "Peau Grasse": {"Acné": 1.0, "Pores Dilatés": 0.9, "Rougeurs": 0.4, "Rides et Ridules": 0.3, "Sécheresse": 0.1},
    "Peau Mixte": {"Pores Dilatés": 0.8, "Acné": 0.7, "Sécheresse": 0.6, "Rougeurs": 0.5, "Rides et Ridules": 0.4},
    "Peau Sensible": {"Rougeurs": 1.0, "Sécheresse": 0.7, "Rides et Ridules": 0.5, "Acné": 0.3, "Pores Dilatés": 0.2},
    "Peau Acnéique": {"Acné": 1.0, "Pores Dilatés": 0.8, "Rougeurs": 0.6, "Sécheresse": 0.2, "Rides et Ridules": 0.1},
    "Peau Mature": {"Rides et Ridules": 1.0, "Sécheresse": 0.8, "Rougeurs": 0.5, "Pores Dilatés": 0.4, "Acné": 0.1},
}


@dataclass(frozen=True)
class Step:
    title: str
    moment: str
    gesture: str


STEPS = {
    "nettoyant": Step("Nettoyer", "matin et soir", "Massez sur peau humide, puis rincez à l'eau tiède."),
    "sérum": Step("Traiter", "matin et soir", "Deux ou trois gouttes sur peau propre."),
    "hydratant": Step("Hydrater", "matin et soir", "Une noisette sur le visage et le cou."),
    "protection": Step("Protéger", "le matin", "En dernier, en couche généreuse. À renouveler en cas d'exposition."),
}
ROUTINE_STEPS = tuple(STEPS)
OPTIONAL_STEP = "sérum"  # la première étape retirée quand le budget est serré


def euros(amount: float) -> str:
    return f"{amount:.2f} €".replace(".", ",")


def total_price(routine: dict[str, dict]) -> float:
    return round(sum(product["price"] for product in routine.values()), 2)


def _ingredient_safety(ingredients: list[dict]) -> float:
    if not ingredients:
        return 0.5

    def safety(ingredient: dict) -> float:
        risks = (ingredient["potential_risks"] or "").lower()
        if not risks or "aucun" in risks:
            return 1.0
        return 0.7 if "rarement" in risks or "temporaire" in risks else 0.3

    return sum(map(safety, ingredients)) / len(ingredients)


class ProductRecommendationEngine:
    def __init__(self, db: BeautyDatabase):
        self.db = db

    def score(self, product: dict, diagnosis: Diagnosis) -> float:
        """Score de compatibilité entre 0 et 1."""
        skin_type = diagnosis.skin_type.name if diagnosis.skin_type else None
        compatibility = COMPATIBILITY.get(skin_type, {})
        problems = diagnosis.skin_problems
        problem_score = sum(
            compatibility.get(problem.name, 0.5) * problem.confidence
            for problem in problems
            if problem.name in product["skin_problems"]
        ) / (len(problems) or 1)
        criteria = {
            "skin_type": float(skin_type in product["skin_types"]),
            "skin_problems": problem_score,
            "bio_certified": float(product["bio_certified"]),
            "price": max(0.0, 1 - product["price"] / MAX_PRICE),
            "ingredient_safety": _ingredient_safety(product["ingredients"]),
        }
        return round(sum(WEIGHTS[name] * value for name, value in criteria.items()), 3)

    def recommend(self, diagnosis: Diagnosis, max_products: int | None = 5) -> list[dict]:
        """Produits adaptés au type de peau ou à un problème, du plus compatible au moins compatible."""
        skin_type = diagnosis.skin_type.name if diagnosis.skin_type else None
        relevant = [
            {**product, "score": self.score(product, diagnosis)}
            for product in self.db.get_products()
            if skin_type in product["skin_types"] or set(diagnosis.problem_names) & set(product["skin_problems"])
        ]
        return sorted(relevant, key=lambda product: product["score"], reverse=True)[:max_products]

    def routine(self, diagnosis: Diagnosis, budget: float | None = None) -> dict[str, dict]:
        """Le meilleur produit pour chaque étape : nettoyer, traiter, hydrater, protéger.

        Avec un budget, on garde d'abord le plus d'étapes essentielles possible, puis le sérum, puis la compatibilité.
        """
        products = self.recommend(diagnosis, max_products=None)
        choices = [[None, *(p for p in products if p["category"] == step)] for step in ROUTINE_STEPS]

        def quality(routine: dict[str, dict]) -> tuple:
            essentials = len(routine.keys() - {OPTIONAL_STEP})
            return essentials, OPTIONAL_STEP in routine, sum(product["score"] for product in routine.values())

        routines = (
            {step: product for step, product in zip(ROUTINE_STEPS, choice, strict=True) if product}
            for choice in combinations(*choices)
        )
        return max((r for r in routines if budget is None or total_price(r) <= budget), key=quality, default={})

    @staticmethod
    def explain(product: dict, diagnosis: Diagnosis) -> str:
        """Phrase expliquant pourquoi le produit est proposé."""
        reasons = []
        if diagnosis.skin_type and diagnosis.skin_type.name in product["skin_types"]:
            reasons.append(f"Convient au profil « {diagnosis.skin_type.name.lower()} ».")
        targeted = [name.lower() for name in diagnosis.problem_names if name in product["skin_problems"]]
        if targeted:
            reasons.append(f"Cible : {', '.join(targeted)}.")
        if product["ingredients"]:
            details = (f"{i['name']} ({i['benefits'][:1].lower()}{i['benefits'][1:]})" for i in product["ingredients"])
            reasons.append(f"Ingrédients clés : {', '.join(details)}.")
        return " ".join(reasons)
