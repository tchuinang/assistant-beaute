"""Agent LangGraph avec un faux modèle : aucun appel réseau, aucune clé API."""

import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from beauty_agent.agent import BeautyAgent, GuidedAdvisor, build_tools, create_advisor

ANSWERS = [("user", "Ma peau est sèche"), ("user", "Elle tiraille"), ("user", "J'ai des squames")]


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
        "conseils_entretien": {"type_de_peau", "problemes"},
    }


def test_agent_calls_the_catalogue_then_answers(db):
    call = {"name": "recommander_produits", "args": {"type_de_peau": "Peau Sèche", "problemes": ["Sécheresse"]}}
    model = fake_model(AIMessage("", tool_calls=[{**call, "id": "1"}]), AIMessage("Voici votre routine."))

    assert BeautyAgent(db, model).reply(ANSWERS) == "Voici votre routine."

    tool_message = model.received[1][-1]
    assert isinstance(tool_message, ToolMessage)
    assert "Sérum Hydratant Intense" in [product["nom"] for product in json.loads(tool_message.content)]


def test_prompt_follows_the_conversation(db):
    model = fake_model(AIMessage("Question ?"), AIMessage("Résumé."))
    agent = BeautyAgent(db, model)
    agent.reply(ANSWERS[:1])
    agent.reply(ANSWERS)

    first, last = (messages[0] for messages in model.received)
    assert isinstance(first, SystemMessage)
    assert "Question suggérée" in first.content
    assert "Peau Sèche" in last.content
    assert "proposer une routine" in last.content


def test_answer_made_of_blocks_is_converted_to_text(db):
    model = fake_model(AIMessage([{"type": "text", "text": "Bonjour "}, {"type": "text", "text": "!"}]))
    assert BeautyAgent(db, model).reply(ANSWERS[:1]) == "Bonjour !"


def test_unknown_profile_is_reported_to_the_model(db):
    tools = {tool.name: tool for tool in build_tools(db)}
    answer = tools["recommander_produits"].invoke({"type_de_peau": "Peau Bleue", "problemes": []})
    assert answer == "Aucun produit ne correspond à ce profil."


def test_guided_mode_is_used_without_api_key(db, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    advisor = create_advisor(db)
    assert isinstance(advisor, GuidedAdvisor)
    assert "?" in advisor.reply(ANSWERS[:1])
    assert "peau sèche" in advisor.reply(ANSWERS)


def test_guided_mode_asks_again_when_answers_are_vague(db):
    assert "pas assez d'indices" in GuidedAdvisor(db).reply([("user", "Bonjour")] * 3)
