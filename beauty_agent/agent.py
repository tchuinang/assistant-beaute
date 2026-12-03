"""Agent conversationnel : LangGraph + Claude, ou dialogue guidé si aucune clé API n'est configurée."""

import json
import logging
from typing import Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool, tool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .config import anthropic_api_key, claude_model, max_ai_replies_per_day, max_photos_per_day
from .consultation import Consultation, History
from .database import BeautyDatabase
from .diagnostic import Diagnosis, Finding, SkinDiagnosticSystem
from .quota import DailyQuota
from .recommendation import ProductRecommendationEngine, total_price
from .vision import PhotoAnalyst

logger = logging.getLogger(__name__)

MAX_AI_REPLIES_PER_CONVERSATION = 10
# Modèles qui acceptent un modèle de secours quand le filtre de sécurité bloque une demande à tort.
FALLBACK_MODELS = ("claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5")

SYSTEM_PROMPT = """Tu es un conseiller en cosmétique bio. Tu réponds en français, avec chaleur et en quelques phrases.

Règles :
- Pose une seule question à la fois pour comprendre le type de peau et les désagréments.
- Ne cite que des produits et des conseils donnés ici ou par tes outils. N'invente jamais un produit ni un prix.
- Pour une autre routine (budget, produit à remplacer, autre profil), utilise composer_routine : il calcule le total.
- Tu as déjà salué la personne et posé la première question : ne te présente pas à nouveau.
- Tu n'es pas médecin : ne pose pas de diagnostic médical. En cas de douleur, de lésion ou de problème qui dure, \
conseille de consulter un ou une dermatologue.

Étape actuelle : {stage}
Estimation automatique à partir des réponses et de la photo : {diagnosis}
Photo : {photo}
Budget total : {budget}"""
STAGE_QUESTIONS = "comprendre la peau de la personne. Question à poser, avec tes mots : {question}"
STAGE_ADVICE = """résumer le profil et répondre à la personne. Sa routine est déjà affichée sous la conversation, avec \
les prix et les conseils : appuie-toi sur elle sans tout répéter.
Routine affichée : {routine}"""


class Advisor(Protocol):
    def reply(self, consultation: Consultation) -> str: ...


def describe(diagnosis: Diagnosis) -> str:
    skin_type = diagnosis.skin_type.name if diagnosis.skin_type else "type de peau encore inconnu"
    problems = ", ".join(diagnosis.problem_names) or "aucun problème repéré"
    return f"{skin_type} ; {problems}"


class BeautyAgent:
    """Agent LangGraph : le modèle mène la conversation et interroge le catalogue avec des outils."""

    def __init__(self, db: BeautyDatabase, llm: BaseChatModel):
        self.diagnostic = SkinDiagnosticSystem()
        self.engine = ProductRecommendationEngine(db)
        tools = build_tools(db)
        model = llm.bind_tools(tools)

        def call_model(state: MessagesState) -> dict:
            return {"messages": [model.invoke(state["messages"])]}

        workflow = StateGraph(MessagesState)
        workflow.add_node("agent", call_model)
        workflow.add_node("tools", ToolNode(tools))
        workflow.add_edge(START, "agent")
        workflow.add_conditional_edges("agent", tools_condition)
        workflow.add_edge("tools", "agent")
        self.graph = workflow.compile()

    def _prompt(self, consultation: Consultation) -> str:
        diagnosis, budget, photo = consultation.diagnosis, consultation.budget, consultation.photo
        if consultation.ready:
            routine = routine_summary(self.engine.routine(diagnosis, budget))
            stage = STAGE_ADVICE.format(routine=json.dumps(routine, ensure_ascii=False))
        else:
            stage = STAGE_QUESTIONS.format(question=self.diagnostic.next_question(consultation.responses))
        return SYSTEM_PROMPT.format(
            stage=stage,
            diagnosis=describe(diagnosis),
            photo=" ; ".join(photo.observations) or "rien de particulier" if photo else "aucune",
            budget=f"{budget:g} €" if budget else "non précisé",
        )

    def reply(self, consultation: Consultation) -> str:
        messages: list[BaseMessage] = [SystemMessage(self._prompt(consultation))]
        messages += [
            HumanMessage(text) if role == "user" else AIMessage(text)
            for role, text in _from_first_user(consultation.history)
        ]
        result = self.graph.invoke({"messages": messages}, {"recursion_limit": 12})
        answer = result["messages"][-1]
        if answer.response_metadata.get("stop_reason") == "refusal":
            return "Je ne peux pas répondre à cette demande. Parlons plutôt de votre peau et de vos soins."
        return _text(answer)


class GuidedAdvisor:
    """Dialogue sans modèle de langage : trois questions, puis un résumé fondé sur les règles."""

    def __init__(self, db: BeautyDatabase):
        self.diagnostic = SkinDiagnosticSystem()
        self.engine = ProductRecommendationEngine(db)

    def reply(self, consultation: Consultation) -> str:
        question = self.diagnostic.next_question(consultation.responses)
        if question and not consultation.ready:
            return f"Merci pour ces précisions. {question}"
        diagnosis = consultation.diagnosis
        routine = self.engine.routine(diagnosis, consultation.budget)
        if not routine and consultation.budget and self.engine.routine(diagnosis):
            return (
                f"Aucun produit adapté ne tient dans un budget de {consultation.budget:g} €. Pouvez-vous l'augmenter ?"
            )
        if not routine:
            return (
                "Je n'ai pas assez d'indices pour estimer votre type de peau. Est-ce qu'elle tiraille, brille, "
                "rougit ou présente des imperfections ?"
            )
        profile = diagnosis.skin_type.name if diagnosis.skin_type else "à préciser"
        return (
            f"D'après vos réponses, votre profil est : {profile.lower()}. Je vous propose de commencer par "
            f"« {next(iter(routine.values()))['name']} ». Votre routine et les conseils sont affichés plus bas."
        )


class LimitedAdvisor:
    """Utilise l'agent Claude dans la limite du quota, et les questions guidées au-delà ou en cas de panne."""

    def __init__(self, ai: Advisor, guided: Advisor, daily_limit: int):
        self.ai, self.guided = ai, guided
        self.quota = DailyQuota(daily_limit)

    def reply(self, consultation: Consultation) -> str:
        if len(consultation.responses) <= MAX_AI_REPLIES_PER_CONVERSATION and self.quota.take():
            try:
                if answer := self.ai.reply(consultation).strip():
                    return answer
                logger.warning("Réponse vide de Claude")
            except Exception:
                logger.exception("Claude est indisponible, passage aux questions guidées")
        return self.guided.reply(consultation)


def routine_summary(routine: dict[str, dict]) -> dict:
    """Routine et total, sous une forme courte pour le modèle."""
    steps = [
        {"etape": step, "nom": product["name"], "marque": product["brand"], "prix_euros": product["price"]}
        for step, product in routine.items()
    ]
    return {"produits": steps, "total_euros": total_price(routine)}


def build_tools(db: BeautyDatabase) -> list[BaseTool]:
    """Outils donnés au modèle. Ils lisent la base et ne modifient rien."""
    engine = ProductRecommendationEngine(db)

    @tool
    def lister_profils() -> str:
        """Liste les types de peau et les problèmes connus, avec leurs noms exacts."""
        types = [{"nom": t["name"], "signes": t["characteristics"]} for t in db.get_skin_types()]
        problems = [{"nom": p["name"], "description": p["description"]} for p in db.get_skin_problems()]
        return json.dumps({"types_de_peau": types, "problemes": problems}, ensure_ascii=False)

    @tool
    def recommander_produits(type_de_peau: str, problemes: list[str]) -> str:
        """Recommande des produits du catalogue pour un type de peau et des problèmes (noms exacts)."""
        diagnosis = Diagnosis(Finding(type_de_peau, 1.0), [Finding(name, 1.0) for name in problemes])
        products = [
            {
                "nom": p["name"],
                "marque": p["brand"],
                "etape": p["category"],
                "prix_euros": p["price"],
                "certifie_bio": p["bio_certified"],
                "pourquoi": engine.explain(p, diagnosis),
            }
            for p in engine.recommend(diagnosis)
        ]
        return json.dumps(products, ensure_ascii=False) if products else "Aucun produit ne correspond à ce profil."

    @tool
    def composer_routine(type_de_peau: str, problemes: list[str], budget_max_euros: float | None = None) -> str:
        """Compose la meilleure routine (un produit par étape) sans dépasser un budget total, et calcule le total."""
        diagnosis = Diagnosis(Finding(type_de_peau, 1.0), [Finding(name, 1.0) for name in problemes])
        routine = engine.routine(diagnosis, budget_max_euros)
        if not routine:
            return "Aucune routine ne correspond à ce profil et à ce budget."
        return json.dumps(routine_summary(routine), ensure_ascii=False)

    @tool
    def conseils_entretien(type_de_peau: str, problemes: list[str]) -> str:
        """Donne des conseils d'entretien pour un type de peau et des problèmes (noms exacts)."""
        tips = db.get_care_tips(type_de_peau, problemes)
        return json.dumps(tips, ensure_ascii=False) if tips else "Aucun conseil ne correspond à ce profil."

    return [lister_profils, recommander_produits, composer_routine, conseils_entretien]


def create_advisor(db: BeautyDatabase) -> Advisor:
    """Agent Claude si ANTHROPIC_API_KEY est définie, dialogue guidé sinon."""
    guided = GuidedAdvisor(db)
    if not anthropic_api_key():
        return guided
    return LimitedAdvisor(BeautyAgent(db, create_claude()), guided, max_ai_replies_per_day())


def create_photo_analyst() -> PhotoAnalyst | None:
    """Analyse de photo si ANTHROPIC_API_KEY est définie."""
    return PhotoAnalyst(create_claude(), DailyQuota(max_photos_per_day())) if anthropic_api_key() else None


def create_claude() -> BaseChatModel:
    from langchain_anthropic import ChatAnthropic

    model = claude_model()
    options = {}
    if model in FALLBACK_MODELS:
        options = {"betas": ["server-side-fallback-2026-07-01"], "model_kwargs": {"fallbacks": "default"}}
    return ChatAnthropic(
        model=model,
        api_key=anthropic_api_key(),
        max_tokens=4000,
        effort="low",  # suffisant pour une conversation : réponses plus rapides et moins chères
        timeout=60,
        max_retries=2,
        **options,
    )


def _from_first_user(history: History) -> History:
    """L'API attend une conversation qui commence par la personne : on retire le message d'accueil."""
    first = next((i for i, (role, _) in enumerate(history) if role == "user"), len(history))
    return history[first:]


def _text(message: BaseMessage) -> str:
    """Texte d'une réponse, que le modèle renvoie une chaîne ou une liste de blocs."""
    if isinstance(message.content, str):
        return message.content
    blocks = (b if isinstance(b, str) else b.get("text", "") for b in message.content)
    return "".join(blocks)
