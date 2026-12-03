"""Interface web de l'assistant : streamlit run app.py"""

import logging

import streamlit as st

from beauty_agent import look
from beauty_agent.agent import Advisor, LimitedAdvisor, create_advisor, create_photo_analyst
from beauty_agent.consultation import Consultation
from beauty_agent.database import BeautyDatabase
from beauty_agent.diagnostic import QUESTIONS, QUICK_REPLIES
from beauty_agent.recommendation import ProductRecommendationEngine
from beauty_agent.report import build_report
from beauty_agent.vision import PhotoAnalyst, PhotoError

logger = logging.getLogger(__name__)

WELCOME = f"Bonjour ! Je vous aide à trouver des soins adaptés à votre peau. {QUESTIONS[0]}"
MAX_PHOTOS_PER_VISIT = 3


@st.cache_resource
def load_services() -> tuple[BeautyDatabase, Advisor, PhotoAnalyst | None]:
    db = BeautyDatabase()
    return db, create_advisor(db), create_photo_analyst()


def new_consultation() -> None:
    state = st.session_state
    state.consultation = Consultation([("assistant", WELCOME)])
    state.budget = None
    state.photos_sent = state.get("photos_sent", 0)
    state.visit = state.get("visit", 0) + 1  # change la clé des champs, ce qui les vide


def show_message(role: str, text: str) -> None:
    with st.chat_message(role, avatar="🌿" if role == "assistant" else ":material/person:"):
        st.write(text)


def show_conversation(consultation: Consultation, advisor: Advisor) -> None:
    chat = st.container(height=430 if len(consultation.history) > 1 else 190, key="chat")
    with chat:
        for role, text in consultation.history:
            show_message(role, text)

    message = None
    step = len(consultation.responses)
    if not consultation.ready:
        with st.container(horizontal=True, gap="small"):
            for label, reply in QUICK_REPLIES[step].items():
                if st.button(label, key=f"reply-{step}-{label}"):
                    message = reply
    message = st.chat_input("Décrivez votre peau, ou posez une question…", max_chars=500) or message
    if not message:
        return

    consultation.add_message(message)
    st.session_state.budget = consultation.budget
    with chat:
        show_message("user", message)
        with st.chat_message("assistant", avatar="🌿"), st.spinner("Je réfléchis à votre réponse…"):
            try:
                answer = advisor.reply(consultation)
            except Exception:
                logger.exception("Réponse de l'agent impossible")
                answer = "Je n'arrive pas à répondre pour le moment. Réessayez dans un instant."
    consultation.history.append(("assistant", answer))
    st.rerun()


def show_photo_form(consultation: Consultation, analyst: PhotoAnalyst | None) -> None:
    with st.expander("Montrer une photo (facultatif)", icon=":material/photo_camera:"):
        if analyst is None:
            st.caption("L'analyse de photo demande une clé API Claude. Les questions suffisent pour avoir une routine.")
            return
        if st.session_state.photos_sent >= MAX_PHOTOS_PER_VISIT:
            st.caption("Vous avez atteint la limite de photos pour cette visite.")
            return
        key = f"{st.session_state.visit}-{st.session_state.photos_sent}"
        st.caption("Visage seul, sans maquillage ni filtre, à la lumière du jour.")
        agreed = st.checkbox(
            "C'est une photo de moi, je suis majeur·e et j'accepte qu'elle soit envoyée à Claude (Anthropic) "
            "pour être analysée.",
            key=f"agreed-{key}",
        )
        st.caption("Cette application ne l'enregistre pas. Anthropic applique ses propres règles de conservation.")
        if not agreed:
            return
        source = st.segmented_control(
            "Origine de la photo", ("Fichier", "Appareil photo"), default="Fichier", label_visibility="collapsed"
        )
        if source == "Appareil photo":
            photo = st.camera_input("Prendre une photo", key=f"camera-{key}", label_visibility="collapsed")
        else:
            photo = st.file_uploader("Choisir une photo", ("jpg", "jpeg", "png", "webp"), key=f"file-{key}")
        if photo and st.button("Analyser ma peau", type="primary", width="stretch"):
            try:
                with st.spinner("Claude regarde votre photo…"):
                    analysis = analyst.analyze(photo.getvalue())
            except PhotoError as error:
                st.error(str(error))
                return
            consultation.add_photo(analysis)
            st.session_state.photos_sent += 1  # change la clé du champ : la photo quitte la mémoire
            st.rerun()


def show_results(db: BeautyDatabase, consultation: Consultation) -> None:
    engine = ProductRecommendationEngine(db)
    diagnosis = consultation.diagnosis
    routine = engine.routine(diagnosis, consultation.budget)
    if not routine:
        if engine.routine(diagnosis):
            st.info("Aucun produit adapté ne tient dans ce budget. Augmentez-le pour voir une routine.")
        return
    st.header("Votre routine")
    st.html(look.routine_cards(routine, {step: engine.explain(p, diagnosis) for step, p in routine.items()}))
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.html(look.routine_total(routine), width="content")
        st.download_button(
            "Télécharger mon bilan",
            lambda: build_report(db, consultation),
            "bilan-de-peau.pdf",
            "application/pdf",
            type="primary",
            icon=":material/download:",
            on_click="ignore",
        )
    skin_type = diagnosis.skin_type.name if diagnosis.skin_type else None
    if tips := db.get_care_tips(skin_type, diagnosis.problem_names):
        st.header("Conseils d'entretien")
        st.html(look.tips_list(tips))


def main() -> None:
    st.set_page_config(page_title="Assistant beauté bio", page_icon="🌿", layout="wide")
    st.html(look.STYLES)
    db, advisor, analyst = load_services()
    if "consultation" not in st.session_state:
        new_consultation()
    consultation: Consultation = st.session_state.consultation
    started = len(consultation.history) > 1

    st.html(look.top_bar() if started else look.hero())
    conversation, panel = st.columns((1.7, 1), gap="medium")
    with conversation:
        show_conversation(consultation, advisor)
    with panel:
        st.html(look.profile_card(consultation.diagnosis))
        show_photo_form(consultation, analyst)
        consultation.budget = st.number_input(
            "Budget total (€)", 10.0, 9999.0, None, 5.0, format="%.0f", placeholder="Sans limite", key="budget"
        )
        if started:
            st.button("Nouvelle consultation", on_click=new_consultation, width="stretch", icon=":material/refresh:")
    if consultation.ready:
        show_results(db, consultation)

    mode = "agent Claude" if isinstance(advisor, LimitedAdvisor) else "questions guidées (sans clé API)"
    st.caption(
        "Démonstration : marques, produits et prix fictifs. Ces conseils cosmétiques ne remplacent pas l'avis "
        f"d'un ou une dermatologue. Mode : {mode}."
    )


main()
