"""État d'une consultation : conversation, photo analysée et budget."""

import re
from dataclasses import dataclass, field

from .diagnostic import QUESTIONS, Diagnosis, SkinDiagnosticSystem, combine, normalize
from .vision import PhotoAnalysis

# Une conversation est une liste de (« user » ou « assistant », texte), du plus ancien au plus récent.
History = list[tuple[str, str]]

_AMOUNT = r"([1-9]\d{1,3})(?:[.,]\d{1,2})?"
_CURRENCY = r"\s*(?:€|euros?\b)"
_BUDGET = re.compile(
    rf"\bbudget\D{{0,25}}{_AMOUNT}(?!\s*ans)"
    rf"|\b(?:moins de|pas plus de|maximum|max|jusqu'a|depasser)\s+{_AMOUNT}{_CURRENCY}"
    rf"|{_AMOUNT}{_CURRENCY}\s*(?:max|maximum|au plus|de budget)\b"
)


def find_budget(text: str) -> float | None:
    """Budget annoncé dans un message (« moins de 50 € »), ou None."""
    match = _BUDGET.search(normalize(text))
    return float(next(filter(None, match.groups()))) if match else None


@dataclass
class Consultation:
    history: History = field(default_factory=list)
    photo: PhotoAnalysis | None = None
    budget: float | None = None

    def add_message(self, text: str) -> None:
        self.history.append(("user", text))
        self.budget = find_budget(text) or self.budget

    def add_photo(self, analysis: PhotoAnalysis) -> None:
        self.photo = analysis
        self.history.append(("assistant", analysis.message()))

    @property
    def responses(self) -> list[str]:
        return [text for role, text in self.history if role == "user"]

    @property
    def diagnosis(self) -> Diagnosis:
        """Diagnostic tiré des réponses, complété par ce que montre la photo."""
        diagnosis = SkinDiagnosticSystem().diagnose(self.responses)
        if not self.photo:
            return diagnosis
        return combine(diagnosis, self.photo.type_de_peau, self.photo.problemes, self.responses)

    @property
    def ready(self) -> bool:
        """Assez d'éléments pour proposer une routine : trois réponses, ou une photo."""
        return len(self.responses) >= len(QUESTIONS) or self.photo is not None
