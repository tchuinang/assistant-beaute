"""Interface web de l'assistant : streamlit run app.py"""

import logging

import streamlit as st

from beauty_agent.agent import Advisor, LimitedAdvisor, create_advisor, user_responses
from beauty_agent.database import BeautyDatabase
from beauty_agent.diagnostic import QUESTIONS, Diagnosis, SkinDiagnosticSystem
from beauty_agent.recommendation import ProductRecommendationEngine

logger = logging.getLogger(__name__)

WELCOME = f"Bonjour ! Je vous aide à trouver des soins adaptés à votre peau. {QUESTIONS[0]}"
STEP_TITLES = {
    "nettoyant": "1. Nettoyer",
    "sérum": "2. Traiter",
    "hydratant": "3. Hydrater",
    "protection": "4. Protéger",
}


@st.cache_resource
def load_services() -> tuple[BeautyDatabase, Advisor]:
    db = BeautyDatabase()
    return db, create_advisor(db)


def show_profile(diagnosis: Diagnosis, with_ai: bool) -> None:
    with st.sidebar:
        st.header("Votre profil")
        if diagnosis.skin_type:
            st.metric("Type de peau estimé", diagnosis.skin_type.name)
            st.progress(diagnosis.skin_type.confidence, f"Confiance : {diagnosis.skin_type.confidence:.0%}")
        else:
            st.caption("Répondez aux questions pour voir votre profil.")
        if diagnosis.skin_problems:
            st.subheader("Points repérés")
            for problem in diagnosis.skin_problems:
                st.progress(problem.confidence, f"{problem.name} : {problem.confidence:.0%}")
        st.divider()
        if st.button("Nouvelle consultation", width="stretch"):
            st.session_state.history = [("assistant", WELCOME)]
            st.rerun()
        st.caption("Mode : agent Claude" if with_ai else "Mode : questions guidées (sans clé API)")


def show_routine(db: BeautyDatabase, diagnosis: Diagnosis) -> None:
    engine = ProductRecommendationEngine(db)
    routine = engine.routine(diagnosis)
    if not routine:
        return
    st.subheader("Votre routine")
    for column, (step, product) in zip(st.columns(len(routine)), routine.items(), strict=True):
        with column, st.container(border=True, height="stretch"):
            st.caption(STEP_TITLES[step])
            st.markdown(f"**{product['name']}**")
            st.caption(f"{product['brand']}{' · certifié bio' if product['bio_certified'] else ''}")
            st.markdown(f"{product['price']:.2f} €".replace(".", ","))
            st.progress(product["score"], f"Compatibilité : {product['score']:.0%}")
            with st.expander("Pourquoi ce produit ?"):
                st.write(engine.explain(product, diagnosis))

    skin_type = diagnosis.skin_type.name if diagnosis.skin_type else None
    if tips := db.get_care_tips(skin_type, diagnosis.problem_names):
        st.subheader("Conseils d'entretien")
        for tip in tips:
            st.markdown(f"- **{tip['title']}** : {tip['content']}")


def main() -> None:
    st.set_page_config(page_title="Assistant beauté bio", page_icon="🌿", layout="wide")
    st.title("🌿 Assistant beauté bio")
    st.caption("Des soins naturels adaptés à votre peau. Catalogue de démonstration : marques et produits fictifs.")

    db, advisor = load_services()
    history = st.session_state.setdefault("history", [("assistant", WELCOME)])

    message = st.chat_input("Décrivez votre peau…", max_chars=500)
    if message:
        history.append(("user", message))
        with st.spinner("Analyse de votre réponse…"):
            try:
                history.append(("assistant", advisor.reply(history)))
            except Exception:
                logger.exception("Réponse de l'agent impossible")
                history.append(("assistant", "Je n'arrive pas à répondre pour le moment. Réessayez dans un instant."))

    responses = user_responses(history)
    diagnosis = SkinDiagnosticSystem().diagnose(responses)
    show_profile(diagnosis, with_ai=isinstance(advisor, LimitedAdvisor))
    for role, text in history:
        with st.chat_message(role, avatar="🌿" if role == "assistant" else None):
            st.write(text)
    if len(responses) >= len(QUESTIONS):
        show_routine(db, diagnosis)
    st.caption("Ces conseils cosmétiques ne remplacent pas l'avis d'un ou une dermatologue.")


main()
