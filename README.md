# 🌿 Assistant beauté bio

[![Tests](https://github.com/tchuinang/assistant-beaute/actions/workflows/tests.yml/badge.svg)](https://github.com/tchuinang/assistant-beaute/actions/workflows/tests.yml)

Un conseiller cosmétique qui discute, **analyse une photo du visage avec Claude**, estime le type de peau, puis compose une routine de soins bio adaptée au budget. Le bilan se télécharge en PDF.

**▶️ [Essayer la démo en ligne](https://assistant-beaute.streamlit.app)** (avec l'agent Claude, 40 réponses par jour pour tous les visiteurs, puis questions guidées. Après une période sans visite, l'application met un peu de temps à se réveiller.)

![Profil, conversation et routine proposés par l'assistant](docs/apercu.png)

> Projet personnel. Les marques, les produits et les prix sont fictifs. Les conseils ne remplacent pas l'avis d'un ou une dermatologue.

## Fonctionnalités

- **Conversation** avec un agent LangGraph et Claude, qui consulte le catalogue grâce à des outils au lieu d'inventer des produits.
- **Analyse de photo** (facultative) : Claude décrit la peau visible et renvoie une réponse structurée, vérifiée avec Pydantic. Elle complète les réponses de la personne sans les remplacer.
- **Budget** : écrit dans la conversation (« moins de 50 € ») ou dans un champ. La routine garde d'abord les étapes essentielles.
- **Bilan PDF** : profil, routine, gestes, prix total et conseils.
- **Mode guidé sans clé API** : trois questions suffisent pour tester l'application gratuitement, sans photo.
- **Diagnostic par règles**, qui gère les accents et les négations (« je n'ai pas de rides »).
- **Score expliqué** : type de peau, problèmes repérés, certification bio, prix et tolérance des ingrédients.
- **Routine en quatre étapes** : nettoyer, traiter, hydrater, protéger.

## Installer sur son ordinateur

Il faut Python 3.11 ou plus récent.

```bash
git clone https://github.com/tchuinang/assistant-beaute.git
cd assistant-beaute
python -m venv .venv
source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

L'application s'ouvre sur http://localhost:8501. La base de démonstration (SQLite) est créée au premier lancement.

### Activer l'agent Claude

1. Copiez `.env.example` en `.env`.
2. Renseignez `ANTHROPIC_API_KEY` (clé à créer sur la [console Claude](https://platform.claude.com)). L'usage de l'API est payant.
3. Relancez l'application.

Pour maîtriser les coûts, l'agent donne au plus 10 réponses par conversation et 40 par jour (`MAX_AI_REPLIES_PER_DAY`), et analyse 15 photos par jour (`MAX_PHOTOS_PER_DAY`). Au-delà, ou si l'API ne répond pas, l'application passe aux questions guidées. Les compteurs repartent de zéro si l'application redémarre : fixez aussi une limite de dépenses dans la console.

### Utiliser MySQL

Créez une base et un compte, renseignez `DB_ENGINE=mysql` et les variables `DB_*` dans `.env`, puis :

```bash
python -m beauty_agent.init_db
```

## Photos et vie privée

- La photo n'est envoyée à Claude qu'après l'accord explicite de la personne, qui doit être majeure.
- Avant l'envoi, elle est réduite à 1 024 pixels et ses métadonnées (lieu, date, appareil) sont supprimées.
- L'application ne l'enregistre ni sur le disque ni dans la base. Anthropic applique ses propres règles de conservation.
- Claude a pour consigne de ne pas identifier la personne, de ne nommer aucune maladie et de tenir compte de toutes les carnations.

## Comment ça marche

```mermaid
flowchart LR
    U[Personne] --> S[Interface Streamlit]
    S --> A{Clé Claude et quota ?}
    A -- oui --> L[Agent LangGraph]
    A -- non --> G[Questions guidées]
    L <--> T[Outils : profils, produits, routine, conseils]
    S -- photo, avec accord --> V[Vision Claude]
    V --> D
    G --> R[Moteur de recommandation]
    T --> R
    R --> B[(SQLite ou MySQL)]
    S --> D[Diagnostic par règles]
    D --> R
    R --> P[Bilan PDF]
```

Le profil et la routine affichés viennent toujours des règles et du moteur de recommandation. Le modèle de langage mène la conversation, mais ne calcule pas les scores.

| Critère | Poids |
|---|---|
| Produit prévu pour le type de peau | 40 % |
| Problèmes ciblés, pondérés par la confiance | 30 % |
| Certification bio | 10 % |
| Prix | 10 % |
| Tolérance des ingrédients | 10 % |

| Fichier | Rôle |
|---|---|
| `app.py` | Interface Streamlit |
| `beauty_agent/agent.py` | Agent LangGraph, outils et mode guidé |
| `beauty_agent/vision.py` | Préparation et analyse de la photo |
| `beauty_agent/consultation.py` | État d'une consultation : conversation, photo, budget |
| `beauty_agent/diagnostic.py` | Analyse des réponses |
| `beauty_agent/recommendation.py` | Scores, budget, routine et explications |
| `beauty_agent/report.py` | Bilan PDF |
| `beauty_agent/look.py`, `style.css` | Habillage et illustrations |
| `beauty_agent/database.py` | Accès SQLite et MySQL |
| `beauty_agent/data/` | Schéma SQL et catalogue de démonstration |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Les tests utilisent un faux modèle de langage : ils ne demandent ni clé API ni connexion. À chaque envoi, GitHub Actions les lance avec SQLite et avec MySQL.

## Limites connues

- Le diagnostic des réponses repose sur des mots-clés en français.
- L'analyse de photo dépend de la lumière et de l'appareil. Elle n'a pas été validée par des professionnels de la peau.
- Le catalogue contient dix-huit produits fictifs.

## Technologies

Python · LangGraph · LangChain · API Claude (conversation et vision) · Pydantic · ReportLab · Streamlit · MySQL / SQLite · pytest

---

Projet de **Maiva Tchuinang** · [Portfolio](https://porfolio238.netlify.app) · [LinkedIn](https://www.linkedin.com/in/maiva-tchuinang/)
