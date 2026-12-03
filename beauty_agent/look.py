"""Habillage de l'interface : styles, illustrations et blocs HTML. Tout texte variable est échappé."""

import base64
from html import escape
from pathlib import Path

from .diagnostic import Diagnosis
from .recommendation import STEPS, euros, total_price

STYLES = Path(__file__).with_name("style.css")

# Fond et teinte de l'emballage pour chaque marque fictive.
BRANDS = {
    "BioCosm": ("#f7e6d9", "#d98a62"),
    "Pureté Bio": ("#ece8dd", "#a89874"),
    "Éclat Naturel": ("#f8e9c9", "#d9a136"),
    "Verte Beauté": ("#dfeedd", "#5f9a63"),
    "Naturellement Belle": ("#e2e9f1", "#6f8fae"),
}


def _label(y: int, color: str) -> str:
    """Petite feuille et trait, en guise d'étiquette."""
    return (
        f'<path transform="translate(50 {y})" d="M0 8C-9 2-8-8 0-15 8-8 9 2 0 8Z" fill="{color}"/>'
        f'<rect x="35" y="{y + 14}" width="30" height="4" rx="2" fill="{color}"/>'
    )


def _package(category: str, color: str, label: str = "#fff") -> str:
    """Emballage dessiné dans un cadre de 100 × 150, posé sur y = 150."""
    if category == "sérum":  # flacon à pipette
        return (
            '<rect x="40" y="6" width="20" height="30" rx="9" fill="#22332b"/>'
            '<rect x="36" y="32" width="28" height="18" rx="3" fill="#22332b"/>'
            f'<rect x="24" y="50" width="52" height="100" rx="12" fill="{color}"/>{_label(102, label)}'
        )
    if category == "hydratant":  # pot de crème
        return (
            '<rect x="6" y="72" width="88" height="24" rx="6" fill="#22332b"/>'
            f'<path d="M10 96h80v34a20 20 0 0 1-20 20H30a20 20 0 0 1-20-20Z" fill="{color}"/>{_label(122, label)}'
        )
    if category == "protection":  # tube solaire
        rays = "M50 41v-6M50 79v6M31 60h-6M69 60h6M37 47l-4-4M63 47l4-4M37 73l-4 4M63 73l4 4"
        return (
            f'<path d="M20 12h60l-8 108H28Z" fill="{color}"/>'
            '<rect x="28" y="120" width="44" height="30" rx="5" fill="#22332b"/>'
            f'<circle cx="50" cy="60" r="11" fill="{label}"/>'
            f'<path d="{rays}" stroke="{label}" stroke-width="4" stroke-linecap="round"/>'
        )
    return (  # nettoyant : flacon à pompe
        '<path d="M46 34V16H26a6 6 0 0 1 0-10h26a6 6 0 0 1 6 6v22Z" fill="#22332b"/>'
        '<rect x="36" y="32" width="28" height="14" rx="3" fill="#22332b"/>'
        f'<rect x="18" y="46" width="64" height="104" rx="15" fill="{color}"/>{_label(98, label)}'
    )


def _image(svg: str, alt: str = "") -> str:
    data = base64.b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{data}" alt="{escape(alt)}">'


def _product_image(product: dict) -> str:
    background, color = BRANDS.get(product["brand"], ("#e8eee9", "#5f9a63"))
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 180">'
        f'<rect width="300" height="180" fill="{background}"/>'
        '<ellipse cx="150" cy="168" rx="62" ry="6" fill="#0000001a"/>'
        f'<g transform="translate(100 18)">{_package(product["category"], color)}</g></svg>'
    )
    return _image(svg).replace("<img ", f'<img style="background:{background}" ')


def logo() -> str:
    return _image(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" fill="#1f4b3a"/>'
        '<path d="M20 31C9 26 9 14 20 7c11 7 11 19 0 24Z" fill="#f3b795"/><path d="M20 33V17" stroke="#1f4b3a" '
        'stroke-width="2" stroke-linecap="round"/></svg>'
    )


def hero() -> str:
    scene = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 290">'
        '<circle cx="230" cy="190" r="165" fill="#2c614c"/>'
        '<circle cx="318" cy="72" r="34" fill="#f3b795"/>'
        '<path d="M40 290C20 210 50 150 104 112c14 74-8 138-40 178Z" fill="#5f9a63"/>'
        '<path d="M62 290c0-70 14-124 40-172" stroke="#2c614c" stroke-width="4" fill="none"/>'
        f'<g transform="translate(88 50) scale(1.6)">{_package("nettoyant", "#f7e6d9", "#1f4b3a")}</g>'
        f'<g transform="translate(206 110) scale(1.2)">{_package("sérum", "#d98a62")}</g>'
        f'<g transform="translate(296 125) scale(1.1)">{_package("hydratant", "#ece3cf", "#1f4b3a")}</g></svg>'
    )
    return (
        '<section class="hero"><div class="hero-text"><h1>Votre peau, vos soins,<br>votre budget</h1>'
        "<p>Répondez à trois questions ou montrez une photo. L'assistant estime votre type de peau et compose "
        f"une routine bio, à garder en PDF.</p></div>{_image(scene)}</section>"
    )


def top_bar() -> str:
    return f'<header class="bar">{logo()}<h1>Assistant beauté bio</h1></header>'


def percent(value: float) -> str:
    return f"{value:.0%}".replace("%", "\u00a0%")


def profile_card(diagnosis: Diagnosis) -> str:
    def meter(confidence: float) -> str:
        return f'<span class="meter"><i style="width:{confidence:.0%}"></i></span>'

    if not diagnosis.skin_type and not diagnosis.skin_problems:
        return (
            '<section class="profile"><small>Votre profil</small><strong>À découvrir</strong>'
            "<small>Il se remplit au fil de vos réponses.</small></section>"
        )
    name = escape(diagnosis.skin_type.name) if diagnosis.skin_type else "À préciser"
    confidence = f"<small>Confiance : {percent(diagnosis.skin_type.confidence)}</small>" if diagnosis.skin_type else ""
    problems = "".join(f"<li>{escape(p.name)}{meter(p.confidence)}</li>" for p in diagnosis.skin_problems)
    return (
        f'<section class="profile"><small>Votre profil</small><strong>{name}</strong>{confidence}'
        f"{f'<ul>{problems}</ul>' if problems else ''}</section>"
    )


def routine_cards(routine: dict[str, dict], explanations: dict[str, str]) -> str:
    cards = []
    for step, product in routine.items():
        guide = STEPS[step]
        bio = " · certifié bio" if product["bio_certified"] else ""
        cards.append(
            f'<article class="card">{_product_image(product)}<div>'
            f'<span class="step"><b>{guide.title}</b>, {guide.moment}</span><h3>{escape(product["name"])}</h3>'
            f'<span class="brand">{escape(product["brand"])}{bio}</span>'
            f'<span class="row"><span class="price">{euros(product["price"])}</span>'
            f'<span class="match">{percent(product["score"])} compatible</span></span>'
            f"<details><summary>Pourquoi ce produit ?</summary>{escape(explanations[step])}"
            f"<br><br>{guide.gesture}</details></div></article>"
        )
    return f'<div class="cards">{"".join(cards)}</div>'


def routine_total(routine: dict[str, dict]) -> str:
    return f'<p class="total">Total de la routine : <b>{euros(total_price(routine))}</b></p>'


def tips_list(tips: list[dict]) -> str:
    items = "".join(f"<p><b>{escape(tip['title'])}</b>{escape(tip['content'])}</p>" for tip in tips)
    return f'<div class="tips">{items}</div>'
