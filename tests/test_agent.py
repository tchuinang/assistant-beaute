"""Agent LangGraph avec un faux modèle : aucun appel réseau, aucune clé API."""

import json

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from beauty_agent.agent import (
    MAX_AI_REPLIES_PER_CONVERSATION,
    BeautyAgent,
    GuidedAdvisor,
    LimitedAdvisor,
    build_tools,
    create_advisor,
    create_claude,
)
from beauty_agent.consultation import Consultation
from beauty_agent.vision import PhotoAnalysis

ANSWERS = [("user", "Ma peau est sèche"), ("user", "Elle tiraille"), ("user", "J'ai des squames")]
FIRST, FULL = Consultation(ANSWERS[:1]), Consultation(ANSWERS)


class FakeModel(GenericFakeChatModel):
    """Renvoie des réponses prévues et garde les messages reçus."""

    received: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.received.append(messages)
        return super()._generate(messages, *args, **kwargs)


def fake_model(*answers):
    return FakeModel(messages=iter(answers), received=[])


def test_tools_expose_only_useful_arguments(db):
    arguments = {tool.name: set(tool.args) for tool in build_tools(db)}
    assert arguments == {
        "lister_profils": set(),
        "recommander_produits": {"type_de_peau", "problemes"},
        "composer_routine": {"type_de_peau", "problemes", "budget_max_euros"},
        "conseils_entretien": {"type_de_peau", "problemes"},
    }


def test_agent_calls_the_catalogue_then_answers(db):
    call = {"name": "recommander_produits", "args": {"type_de_peau": "Peau Sèche", "problemes": ["Sécheresse"]}}
    model = fake_model(AIMessage("", tool_calls=[{**call, "id": "1"}]), AIMessage("Voici votre routine."))

    assert BeautyAgent(db, model).reply(FULL) == "Voici votre routine."

    tool_message = model.received[1][-1]
    assert isinstance(tool_message, ToolMessage)
    assert "Sérum Hydratant Intense" in [product["nom"] for product in json.loads(tool_message.content)]


def test_prompt_follows_the_conversation(db):
    model = fake_model(AIMessage("Question ?"), AIMessage("Résumé."))
    agent = BeautyAgent(db, model)
    agent.reply(FIRST)
    agent.reply(FULL)

    first, last = (messages[0] for messages in model.received)
    assert isinstance(first, SystemMessage)
    assert "Question à poser" in first.content
    assert "Peau Sèche" in last.content
    assert "Routine affichée" in last.content


def test_answer_made_of_blocks_is_converted_to_text(db):
    model = fake_model(AIMessage([{"type": "text", "text": "Bonjour "}, {"type": "text", "text": "!"}]))
    assert BeautyAgent(db, model).reply(FIRST) == "Bonjour !"


def test_unknown_profile_is_reported_to_the_model(db):
    tools = {tool.name: tool for tool in build_tools(db)}
    answer = tools["recommander_produits"].invoke({"type_de_peau": "Peau Bleue", "problemes": []})
    assert answer == "Aucun produit ne correspond à ce profil."


def test_guided_mode_is_used_without_api_key(db, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    advisor = create_advisor(db)
    assert isinstance(advisor, GuidedAdvisor)
    assert "?" in advisor.reply(FIRST)
    assert "peau sèche" in advisor.reply(FULL)


def test_guided_mode_asks_again_when_answers_are_vague(db):
    assert "pas assez d'indices" in GuidedAdvisor(db).reply(Consultation([("user", "Bonjour")] * 3))


def test_welcome_message_is_not_sent_first(db):
    model = fake_model(AIMessage("Question ?"))
    BeautyAgent(db, model).reply(Consultation([("assistant", "Bonjour !"), *ANSWERS[:1]]))
    assert [type(message) for message in model.received[0]] == [SystemMessage, HumanMessage]


def test_refusal_gives_a_clear_answer(db):
    model = fake_model(AIMessage("", response_metadata={"stop_reason": "refusal"}))
    assert "Je ne peux pas répondre" in BeautyAgent(db, model).reply(FIRST)


class FakeAdvisor:
    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def reply(self, consultation):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_daily_quota_is_shared_then_guided_mode_takes_over():
    ai = FakeAdvisor("IA")
    advisor = LimitedAdvisor(ai, FakeAdvisor("guidé"), daily_limit=2)
    assert [advisor.reply(FULL) for _ in range(3)] == ["IA", "IA", "guidé"]
    assert ai.calls == 2


def test_long_conversation_stops_calling_claude():
    ai = FakeAdvisor("IA")
    long = Consultation([("user", "Bonjour")] * (MAX_AI_REPLIES_PER_CONVERSATION + 1))
    assert LimitedAdvisor(ai, FakeAdvisor("guidé"), daily_limit=99).reply(long) == "guidé"
    assert ai.calls == 0


@pytest.mark.parametrize("failure", [ConnectionError("panne"), ""])
def test_guided_mode_replaces_a_failed_answer(failure):
    advisor = LimitedAdvisor(FakeAdvisor(failure), FakeAdvisor("guidé"), daily_limit=5)
    assert advisor.reply(FULL) == "guidé"


def test_claude_request_settings(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle-factice")
    monkeypatch.setenv("CLAUDE_MODEL", "")
    payload = create_claude()._get_request_payload([HumanMessage("Bonjour")])
    assert payload["model"] == "claude-opus-5-5"
    assert payload["output_config"] == {"effort": "low"}
    assert payload["fallbacks"] == "default"

    monkeypatch.setenv("CLAUDE_MODEL", "claude-haiku-5-5")
    assert "fallbacks" not in create_claude()._get_request_payload([HumanMessage("Bonjour")])


def test_agent_knows_the_photo_the_budget_and_the_displayed_routine(db):
    photo = PhotoAnalysis(
        exploitable=True,
        conseil_photo="",
        observations=["Le front brille"],
        type_de_peau="Peau Mixte",
        problemes=["Pores Dilatés"],
        avis_medical=False,
    )
    model = fake_model(AIMessage("Voici."))
    BeautyAgent(db, model).reply(Consultation([("user", "Que me conseillez-vous ?")], photo, 45.0))
    prompt = model.received[0][0].content
    assert "Le front brille" in prompt
    assert "45 €" in prompt
    assert "Peau Mixte" in prompt
    assert "total_euros" in prompt


def test_routine_tool_respects_the_budget(db):
    tools = {tool.name: tool for tool in build_tools(db)}
    profile = {"type_de_peau": "Peau Mixte", "problemes": ["Acné"]}
    routine = json.loads(tools["composer_routine"].invoke({**profile, "budget_max_euros": 40}))
    assert routine["total_euros"] <= 40
    assert routine["total_euros"] == round(sum(p["prix_euros"] for p in routine["produits"]), 2)
    assert "Aucune routine" in tools["composer_routine"].invoke({**profile, "budget_max_euros": 2})


def test_guided_mode_explains_a_budget_that_is_too_low(db):
    assert "budget de 3 €" in GuidedAdvisor(db).reply(Consultation(ANSWERS, budget=3.0))
