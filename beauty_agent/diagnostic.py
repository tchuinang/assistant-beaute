"""Diagnostic de peau par règles : repère des signes dans les réponses, en français."""

import re
import unicodedata
from dataclasses import dataclass, field

# Débuts de mots (expressions régulières) cherchés dans un texte en minuscules et sans accents.
SKIN_TYPE_SIGNS = {
    "Peau Sèche": ["seche", "tiraill", "desquam", "squame", "terne", "rugueu", "inconfort", "deshydrat"],
    "Peau Grasse": [r"gras(?:se)?s?\b", "brill", "luisant", "pores", "points? noirs?", "sebum"],
    "Peau Mixte": ["mixte", r"zone t\b", "front gras", "joues seches"],
    "Peau Sensible": ["sensib", "reacti", "reagi", "rougeur", "irrit", "picot", "demange"],
    "Peau Acnéique": ["acne", "bouton", "imperfection", "inflammat", "pustule"],
    "Peau Mature": [r"rides?\b", "ridule", "fermete", "elasticite", r"taches?\b", "vieilli", "mature"],
    "Peau Normale": ["normale", "equilibree"],
}
SKIN_PROBLEM_SIGNS = {
    "Sécheresse": ["seche", "deshydrat", "tiraill", "squame", "desquam"],
    "Acné": ["acne", "bouton", "imperfection", "points? noirs?", "pustule"],
    "Rougeurs": ["rougeur", "irrit", "rosacee"],
    "Pores Dilatés": [r"pores (?:\w+ )?(?:dilates|visibles)", "texture irreguliere"],
    "Rides et Ridules": [r"rides?\b", "ridule", "fermete", "elasticite"],
}
QUESTIONS = [
    "Comment décririez-vous votre peau au quotidien : sèche, grasse, mixte, sensible ?",
    "Quels sont les principaux désagréments que vous remarquez sur votre visage ?",
    "Comment votre peau réagit-elle après le nettoyage ou avec un nouveau produit ?",
]

# Réponses proposées sous chaque question : texte du bouton et message envoyé.
QUICK_REPLIES = [
    {
        "Sèche": "Ma peau est plutôt sèche.",
        "Grasse": "Ma peau est plutôt grasse.",
        "Mixte": "Ma peau est plutôt mixte.",
        "Sensible": "Ma peau est plutôt sensible.",
        "Je ne sais pas": "Je ne connais pas mon type de peau.",
    },
    {
        "Points noirs": "J'ai des points noirs.",
        "Boutons": "J'ai des boutons.",
        "Rougeurs": "J'ai des rougeurs.",
        "Ridules": "J'ai des ridules.",
        "Rien de gênant": "Rien ne me gêne en particulier.",
    },
    {
        "Elle tiraille": "Elle tiraille après le nettoyage.",
        "Elle brille vite": "Elle brille vite après le nettoyage.",
        "Elle picote": "Elle picote avec un nouveau produit.",
        "Tout va bien": "Elle supporte bien les produits.",
    },
]

_CLAUSE_END = re.compile(r"[.,;:!?\n]|\bmais\b|\bpar contre\b")
# Négation située au plus trois mots avant le signe. « Pas seulement sèche » n'en est pas une.
_NEGATION = re.compile(r"\b(?:pas(?! (?:que|seulement)\b)|sans|aucune?|jamais|ni)\b(?:\W+\w+){0,3}\W*$")


@dataclass(frozen=True)
class Finding:
    name: str
    confidence: float


@dataclass(frozen=True)
class Diagnosis:
    skin_type: Finding | None = None
    skin_problems: list[Finding] = field(default_factory=list)

    @property
    def problem_names(self) -> list[str]:
        return [problem.name for problem in self.skin_problems]


def normalize(text: str) -> str:
    """Minuscules, sans accents, apostrophes simples."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("’", "'"))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _is_present(sign: str, clauses: list[str]) -> bool:
    """Vrai si le signe apparaît au moins une fois sans négation devant lui."""
    return any(
        not _NEGATION.search(clause[: match.start()])
        for clause in clauses
        for match in re.finditer(rf"\b{sign}", clause)
    )


def _findings(signs_by_name: dict[str, list[str]], clauses: list[str]) -> list[Finding]:
    findings = []
    for name, signs in signs_by_name.items():
        count = sum(_is_present(sign, clauses) for sign in signs)
        if count:
            # 1 signe : 50 %, 2 signes : 75 %, 3 signes : 88 %…
            findings.append(Finding(name, round(1 - 0.5**count, 2)))
    return sorted(findings, key=lambda finding: finding.confidence, reverse=True)


def combine(diagnosis: Diagnosis, seen_type: str | None, seen_problems: list[str], responses: list[str]) -> Diagnosis:
    """Complète les réponses par ce que montre une photo, qui compte comme un signe de plus.

    Un type de peau nommé par la personne prime sur la photo. Un simple indice (« points noirs ») ne suffit pas.
    """

    def seen(name: str, known: Finding | None) -> Finding:
        return Finding(name, round(1 - 0.5 * (1 - (known.confidence if known else 0)), 2))

    skin_type = diagnosis.skin_type
    if seen_type and skin_type and skin_type.name == seen_type:
        skin_type = seen(seen_type, skin_type)
    elif seen_type:
        word = normalize(skin_type.name).split()[-1] if skin_type else ""
        if not word or (skin_type.confidence <= 0.5 and word not in normalize(" ".join(responses))):
            skin_type = seen(seen_type, None)
    problems = {problem.name: problem for problem in diagnosis.skin_problems}
    for name in dict.fromkeys(seen_problems):
        problems[name] = seen(name, problems.get(name))
    return Diagnosis(skin_type, sorted(problems.values(), key=lambda finding: finding.confidence, reverse=True))


class SkinDiagnosticSystem:
    """Estime le type de peau et les problèmes à partir des réponses de la personne."""

    def diagnose(self, responses: list[str]) -> Diagnosis:
        clauses = [c for response in responses for c in _CLAUSE_END.split(normalize(response)) if c.strip()]
        types = _findings(SKIN_TYPE_SIGNS, clauses)
        if any(finding.name == "Peau Mixte" for finding in types):
            # Une peau mixte a par définition des zones grasses et sèches : ces signes ne la contredisent pas.
            types = [finding for finding in types if finding.name not in ("Peau Grasse", "Peau Sèche")]
        return Diagnosis(types[0] if types else None, _findings(SKIN_PROBLEM_SIGNS, clauses))

    def next_question(self, responses: list[str]) -> str | None:
        return QUESTIONS[len(responses)] if len(responses) < len(QUESTIONS) else None
