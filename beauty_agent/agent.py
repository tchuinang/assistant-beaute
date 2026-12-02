"""Agent conversationnel : LangGraph + Gemini, ou dialogue guidé si aucune clé API n'est configurée."""

import json
from typing import Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool, tool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .config import gemini_model, google_api_key
from .database import BeautyDatabase
from .diagnostic import Diagnosis, Finding, SkinDiagnosticSystem
from .recommendation import ProductRecommendationEngine

# Une conversation est une liste de (« user » ou « assistant », texte), du plus ancien au plus récent.
History = list[tuple[str, str]]

SYSTEM_PROMPT = """Tu es un conseiller en cosmétique bio. Tu réponds en français, avec chaleur et en quelques phrases.

Règles :
- Pose une seule question à la fois pour comprendre le type de peau et les désagréments.
- Ne cite que des produits et des conseils renvoyés par tes outils. N'invente jamais un produit ni un prix.
- Tu n'es pas médecin : ne pose pas de diagnostic médical. En cas de douleur, de lésion ou de problème qui dure, \
conseille de consulter un ou une dermatologue.

Étape actuelle : {stage}
Estimation automatique à partir des réponses : {diagnosis}"""
STAGE_QUESTIONS = "comprendre la peau de la personne. Question suggérée : {question}"
STAGE_ADVICE = "résumer le profil, puis proposer une routine et des conseils en utilisant tes outils."


class Advisor(Protocol):
    def reply(self, history: History) -> str: ...


def user_responses(history: History) -> list[str]:
    return [text for role, text in history if role == "user"]


def describe(diagnosis: Diagnosis) -> str:
    skin_type = diagnosis.skin_type.name if diagnosis.skin_type else "type de peau encore inconnu"
    problems = ", ".join(diagnosis.problem_names) or "aucun problème repéré"
    return f"{skin_type} ; {problems}"


class BeautyAgent:
    """Agent LangGraph : le modèle mène la conversation et interroge le catalogue avec des outils."""

    def __init__(self, db: BeautyDatabase, llm: BaseChatModel):
        self.diagnostic = SkinDiagnosticSystem()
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

    def reply(self, history: History) -> str:
        responses = user_responses(history)
        question = self.diagnostic.next_question(responses)
        prompt = SYSTEM_PROMPT.format(
            stage=STAGE_QUESTIONS.format(question=question) if question else STAGE_ADVICE,
            diagnosis=describe(self.diagnostic.diagnose(responses)),
        )
        messages: list[BaseMessage] = [SystemMessage(prompt)]
        messages += [HumanMessage(text) if role == "user" else AIMessage(text) for role, text in history]
        result = self.graph.invoke({"messages": messages}, {"recursion_limit": 12})
        return _text(result["messages"][-1])


class GuidedAdvisor:
    """Dialogue sans modèle de langage : trois questions, puis un résumé fondé sur les règles."""

    def __init__(self, db: BeautyDatabase):
        self.diagnostic = SkinDiagnosticSystem()
        self.engine = ProductRecommendationEngine(db)

    def reply(self, history: History) -> str:
        responses = user_responses(history)
        if question := self.diagnostic.next_question(responses):
            return f"Merci pour ces précisions. {question}"
        diagnosis = self.diagnostic.diagnose(responses)
        products = self.engine.recommend(diagnosis, max_products=1)
        if not products:
            return (
                "Je n'ai pas assez d'indices pour estimer votre type de peau. Est-ce qu'elle tiraille, brille, "
                "rougit ou présente des imperfections ?"
            )
        profile = diagnosis.skin_type.name if diagnosis.skin_type else "à préciser"
        return (
            f"D'après vos réponses, votre profil est : {profile.lower()}. Je vous propose de commencer par "
            f"« {products[0]['name']} ». Votre routine et les conseils sont affichés plus bas."
        )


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
    def conseils_entretien(type_de_peau: str, problemes: list[str]) -> str:
        """Donne des conseils d'entretien pour un type de peau et des problèmes (noms exacts)."""
        tips = db.get_care_tips(type_de_peau, problemes)
        return json.dumps(tips, ensure_ascii=False) if tips else "Aucun conseil ne correspond à ce profil."

    return [lister_profils, recommander_produits, conseils_entretien]


def create_advisor(db: BeautyDatabase) -> Advisor:
    """Agent Gemini si GOOGLE_API_KEY est définie, dialogue guidé sinon."""
    if not google_api_key():
        return GuidedAdvisor(db)
    from langchain_google_genai import ChatGoogleGenerativeAI

    return BeautyAgent(db, ChatGoogleGenerativeAI(model=gemini_model(), google_api_key=google_api_key()))


def _text(message: BaseMessage) -> str:
    """Texte d'une réponse, que le modèle renvoie une chaîne ou une liste de blocs."""
    if isinstance(message.content, str):
        return message.content
    blocks = (b if isinstance(b, str) else b.get("text", "") for b in message.content)
    return "".join(blocks)
