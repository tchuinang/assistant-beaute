"""Photo, budget et bilan PDF : aucun appel réseau."""

import io

import pytest
from PIL import Image

from beauty_agent.agent import create_photo_analyst
from beauty_agent.consultation import Consultation, find_budget
from beauty_agent.diagnostic import Diagnosis, Finding, combine
from beauty_agent.quota import DailyQuota
from beauty_agent.recommendation import ProductRecommendationEngine, total_price
from beauty_agent.report import build_report
from beauty_agent.vision import MAX_SIDE, PhotoAnalysis, PhotoAnalyst, PhotoError, prepare_photo


def picture(size=(3000, 2000), image_format="JPEG", **options):
    buffer = io.BytesIO()
    Image.new("RGB", size, "peru").save(buffer, image_format, **options)
    return buffer.getvalue()


def analysis(**changes):
    values = {
        "exploitable": True,
        "conseil_photo": "",
        "observations": ["Le front brille légèrement"],
        "type_de_peau": "Peau Mixte",
        "problemes": ["Pores Dilatés"],
        "avis_medical": False,
    }
    return PhotoAnalysis(**{**values, **changes})


class FakeVision:
    def __init__(self, answer):
        self.answer, self.requests = answer, []

    def with_structured_output(self, schema, **kwargs):
        return self

    def invoke(self, messages):
        self.requests.append(messages)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


# ---------------------------------------------------------------------- photo


def test_photo_is_resized_and_loses_its_metadata():
    exif = Image.Exif()
    exif[0x010F] = "Mon téléphone"
    with Image.open(io.BytesIO(prepare_photo(picture(exif=exif)))) as photo:
        assert max(photo.size) == MAX_SIDE
        assert not photo.getexif()


def test_photo_taken_sideways_is_straightened():
    exif = Image.Exif()
    exif[0x0112] = 6  # à tourner d'un quart de tour
    with Image.open(io.BytesIO(prepare_photo(picture((800, 400), exif=exif)))) as photo:
        assert photo.size == (400, 800)


@pytest.mark.parametrize("data", [b"", b"pas une image", picture()[:200], picture((40, 40), "GIF")])
def test_unreadable_file_gives_a_clear_message(data):
    with pytest.raises(PhotoError, match="JPG ou PNG"):
        prepare_photo(data)


def test_analysis_sends_one_image():
    model = FakeVision(analysis())
    assert PhotoAnalyst(model, DailyQuota(5)).analyze(picture()) == analysis()
    blocks = model.requests[0][1].content
    assert [block["type"] for block in blocks] == ["image", "text"]


def test_photo_quota_stops_the_calls():
    model = FakeVision(analysis())
    analyst = PhotoAnalyst(model, DailyQuota(1))
    analyst.analyze(picture())
    with pytest.raises(PhotoError, match="limite"):
        analyst.analyze(picture())
    assert len(model.requests) == 1


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (ConnectionError("panne"), "n'a pas abouti"),
        (None, "ne peux pas analyser"),
        (analysis(exploitable=False, conseil_photo="Rapprochez-vous de la lumière."), "la lumière"),
        (analysis(exploitable=False), "lumière du jour"),
    ],
)
def test_failed_analysis_gives_a_clear_message(answer, message):
    with pytest.raises(PhotoError, match=message):
        PhotoAnalyst(FakeVision(answer), DailyQuota(5)).analyze(picture())


def test_medical_advice_is_mentioned_without_diagnosis():
    assert "dermatologue" in analysis(avis_medical=True).message()
    assert "dermatologue" not in analysis().message()


def test_no_photo_analysis_without_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert create_photo_analyst() is None


def test_photo_request_uses_structured_output(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle-factice")
    monkeypatch.setenv("CLAUDE_MODEL", "")
    bound = create_photo_analyst().model.steps[0]
    assert bound.kwargs["output_config"]["format"]["type"] == "json_schema"


def test_photo_completes_the_answers():
    consultation = Consultation([("user", "J'ai des pores visibles")])
    assert not consultation.ready
    consultation.add_photo(analysis())
    assert consultation.ready
    assert consultation.diagnosis == Diagnosis(Finding("Peau Mixte", 0.5), [Finding("Pores Dilatés", 0.75)])


def test_answers_win_over_the_photo_for_the_skin_type():
    dry = Diagnosis(Finding("Peau Sèche", 0.5))
    assert combine(dry, "Peau Grasse", [], ["Ma peau est sèche"]).skin_type == Finding("Peau Sèche", 0.5)
    assert combine(dry, "Peau Sèche", [], ["Ma peau est sèche"]).skin_type == Finding("Peau Sèche", 0.75)


# --------------------------------------------------------------------- budget


@pytest.mark.parametrize(
    ("text", "budget"),
    [
        ("J'ai un budget de 50 €", 50),
        ("Mon budget : 45", 45),
        ("Moins de 60 euros si possible", 60),
        ("40,50 € maximum", 40),
        ("Ne pas dépasser 80 €", 80),
        ("J'ai moins de 30 ans", None),
        ("Le sérum à 35 € me plaît", None),
        ("Bonjour", None),
    ],
)
def test_budget_is_found_in_a_message(text, budget):
    assert find_budget(text) == budget


def test_last_budget_is_kept():
    consultation = Consultation()
    for text in ("Moins de 60 €", "Ma peau est sèche", "Finalement, budget de 40 €"):
        consultation.add_message(text)
    assert consultation.budget == 40


@pytest.mark.parametrize("budget", [5, 20, 40, 60, 90])
def test_routine_never_exceeds_the_budget(db, budget):
    engine = ProductRecommendationEngine(db)
    for skin_type in db.get_skin_types():
        assert total_price(engine.routine(Diagnosis(Finding(skin_type["name"], 1.0)), budget)) <= budget


def test_serum_is_dropped_first_when_the_budget_is_tight(db):
    routine = ProductRecommendationEngine(db).routine(Diagnosis(Finding("Peau Mixte", 1.0)), 40)
    assert list(routine) == ["nettoyant", "hydratant", "protection"]


def test_unlimited_routine_keeps_the_best_product_of_each_step(db):
    engine = ProductRecommendationEngine(db)
    diagnosis = Diagnosis(Finding("Peau Sèche", 1.0), [Finding("Sécheresse", 1.0)])
    for step, product in engine.routine(diagnosis).items():
        same_step = [p["score"] for p in engine.recommend(diagnosis, None) if p["category"] == step]
        assert product["score"] == max(same_step)


# ------------------------------------------------------------------------ PDF


def test_report_is_a_pdf_even_with_unusual_characters(db):
    consultation = Consultation(
        [("user", "Ma peau est sèche")], analysis(observations=["Joues <b>sèches</b> & 🌿 nez"]), 50
    )
    pdf = build_report(db, consultation)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 2000


def test_report_does_not_need_a_photo(db):
    assert build_report(db, Consultation([("user", "Ma peau est grasse")])).startswith(b"%PDF")
