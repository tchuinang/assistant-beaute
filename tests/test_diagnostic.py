import pytest

from beauty_agent.diagnostic import QUESTIONS, SkinDiagnosticSystem

system = SkinDiagnosticSystem()


@pytest.mark.parametrize(
    ("response", "skin_type"),
    [
        ("Ma peau est sèche et elle tiraille après la douche.", "Peau Sèche"),
        ("Mon visage brille et j'ai des points noirs.", "Peau Grasse"),
        ("Peau mixte : front gras et joues sèches.", "Peau Mixte"),
        ("Elle réagit vite, avec des picotements.", "Peau Sensible"),
        ("J'ai de l'acné et des boutons inflammatoires.", "Peau Acnéique"),
        ("J'ai des rides et une perte de fermeté.", "Peau Mature"),
        ("Ma peau est normale.", "Peau Normale"),
    ],
)
def test_detects_skin_type(response, skin_type):
    assert system.diagnose([response]).skin_type.name == skin_type


def test_oily_signs_do_not_contradict_combination_skin():
    responses = ["Plutôt mixte, mon front brille.", "J'ai des points noirs sur le nez, mais pas de rides."]
    assert system.diagnose(responses).skin_type.name == "Peau Mixte"


def test_accents_and_case_do_not_matter():
    assert system.diagnose(["PEAU SECHE"]) == system.diagnose(["peau sèche"])


@pytest.mark.parametrize(
    "response",
    ["Je n'ai pas de rides", "Je n'ai jamais eu de boutons", "Une peau sans rougeurs", "Ni rides ni boutons"],
)
def test_negated_signs_are_ignored(response):
    diagnosis = system.diagnose([response])
    assert diagnosis.skin_type is None
    assert diagnosis.skin_problems == []


def test_negation_stops_at_the_end_of_the_clause():
    assert system.diagnose(["Je n'ai pas de rides mais j'ai des boutons"]).problem_names == ["Acné"]


def test_pas_seulement_is_not_a_negation():
    assert "Sécheresse" in system.diagnose(["Elle n'est pas seulement sèche"]).problem_names


def test_confidence_grows_with_distinct_signs_only():
    one = system.diagnose(["J'ai des boutons"]).skin_problems[0].confidence
    repeated = system.diagnose(["J'ai des boutons", "Toujours des boutons"]).skin_problems[0].confidence
    two = system.diagnose(["J'ai des boutons et des points noirs"]).skin_problems[0].confidence
    assert one == repeated == 0.5
    assert two == 0.75


def test_no_sign_means_no_diagnosis():
    assert system.diagnose(["Bonjour !"]).skin_type is None


def test_questions_are_asked_in_order_then_stop():
    assert system.next_question([]) == QUESTIONS[0]
    assert system.next_question(["a"]) == QUESTIONS[1]
    assert system.next_question(["a", "b", "c"]) is None
