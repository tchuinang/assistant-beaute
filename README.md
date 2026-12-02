# 🌿 Assistant beauté bio

[![Tests](https://github.com/tchuinang/assistant-beaute/actions/workflows/tests.yml/badge.svg)](https://github.com/tchuinang/assistant-beaute/actions/workflows/tests.yml)

Un conseiller cosmétique conversationnel : il pose quelques questions, estime le type de peau, puis propose une routine de soins bio avec un score de compatibilité et une explication pour chaque produit.

**▶️ [Essayer la démo en ligne](https://assistant-beaute.streamlit.app)** (avec l'agent Claude, 40 réponses par jour pour tous les visiteurs, puis questions guidées. Après une période sans visite, l'application met un peu de temps à se réveiller.)

![Profil, conversation et routine proposés par l'assistant](docs/apercu.png)

> Prototype personnel. Les marques, les produits et les prix sont fictifs. Les conseils ne remplacent pas l'avis d'un ou une dermatologue.

## Fonctionnalités

- **Conversation** avec un agent LangGraph et Claude, qui consulte le catalogue grâce à des outils au lieu d'inventer des produits.
- **Mode guidé sans clé API** : trois questions suffisent pour tester l'application gratuitement.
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

Pour maîtriser les coûts, l'agent donne au plus 10 réponses par conversation et 40 par jour (`MAX_AI_REPLIES_PER_DAY`). Au-delà, ou si l'API ne répond pas, l'application passe aux questions guidées. Le compteur repart de zéro si l'application redémarre : fixez aussi une limite de dépenses dans la console.

### Utiliser MySQL

Créez une base et un compte, renseignez `DB_ENGINE=mysql` et les variables `DB_*` dans `.env`, puis :

```bash
python -m beauty_agent.init_db
```

## Comment ça marche

```mermaid
flowchart LR
    U[Personne] --> S[Interface Streamlit]
    S --> A{Clé Claude et quota ?}
    A -- oui --> L[Agent LangGraph]
    A -- non --> G[Questions guidées]
    L <--> T[Outils : profils, produits, conseils]
    G --> R[Moteur de recommandation]
    T --> R
    R --> B[(SQLite ou MySQL)]
    S --> D[Diagnostic par règles]
    D --> R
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
| `beauty_agent/diagnostic.py` | Analyse des réponses |
| `beauty_agent/recommendation.py` | Scores, routine et explications |
| `beauty_agent/database.py` | Accès SQLite et MySQL |
| `beauty_agent/data/` | Schéma SQL et catalogue de démonstration |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Les tests utilisent un faux modèle de langage : ils ne demandent ni clé API ni connexion. À chaque envoi, GitHub Actions les lance avec SQLite et avec MySQL.

## Limites connues

- Le diagnostic repose sur des mots-clés en français, pas sur une photo ni sur un avis médical.
- Le catalogue contient neuf produits fictifs.

## Technologies

Python · LangGraph · LangChain · API Claude · Streamlit · MySQL / SQLite · pytest

---

Projet de **Maiva Tchuinang** · [Portfolio](https://porfolio238.netlify.app) · [LinkedIn](https://www.linkedin.com/in/maiva-tchuinang/)
