# bobotrun

Agent LangChain qui répond à des questions en utilisant deux outils : une recherche web (Tavily) et une calculatrice. L'agent est exposé en API REST avec LangServe, et une interface web Gradio permet de lui poser des questions. Le tout tient dans une seule image Docker.

## Aperçu

L'interface après une question de calcul :

![L'interface après la question « Combien font (17 * 23)^2 ? »](docs/interface.png)

Le conteneur en marche, ports publiés uniquement sur 127.0.0.1 :

```
CONTAINER ID   IMAGE      COMMAND             CREATED          STATUS          PORTS                                                NAMES
46f838373966   bobotrun   "python start.py"   18 seconds ago   Up 17 seconds   127.0.0.1:7860->7860/tcp, 127.0.0.1:8000->8000/tcp   bobotrun
```

Le contenu de l'image : fichiers copiés un par un, utilisateur non administrateur :

```
/app:
total 60
drwxr-xr-x 1 root root  4096 Dec 22 17:13 .
drwxr-xr-x 1 root root  4096 Dec 22 17:42 ..
-rwxr-xr-x 1 root root  9153 Dec 22 17:06 agent.py
-rwxr-xr-x 1 root root  4432 Dec 22 16:54 app.py
-rwxr-xr-x 1 root root   420 Dec 22 14:04 requirements.txt
-rwxr-xr-x 1 root root  1131 Dec 22 14:09 server.py
-rwxr-xr-x 1 root root  3096 Dec 22 14:40 start.py
drwxr-xr-x 1 root root  4096 Dec 22 17:13 static
-rwxr-xr-x 1 root root 15170 Dec 22 16:36 style.py

/app/static:
total 76
drwxr-xr-x 1 root root  4096 Dec 22 17:13 .
drwxr-xr-x 1 root root  4096 Dec 22 17:13 ..
-rwxr-xr-x 1 root root 31432 Dec 22 16:12 JetBrainsMono-latin.woff2
-rwxr-xr-x 1 root root  9187 Dec 22 16:13 LICENSES.txt
-rwxr-xr-x 1 root root 22288 Dec 22 16:12 SpaceGrotesk-latin.woff2
bobotrun
```

## Architecture

```
Navigateur
   │  http://127.0.0.1:7860
   ▼
Interface Gradio (app.py, port 7860)
   │  POST http://127.0.0.1:8000/invoke   {"input": "question"}
   ▼
API LangServe (server.py, port 8000)
   │
   ▼
Agent LangChain (agent.py, create_agent)
   ├── Modèle Groq : openai/gpt-oss-120b
   ├── Outil tavily_search : recherche web Tavily
   └── Outil calculatrice : arithmétique sûre
```

Le lanceur `start.py` démarre `server.py` puis `app.py`. Si l'un des deux s'arrête, il termine l'autre et quitte avec un code non nul. Un `docker stop` (signal SIGTERM) ou Ctrl+C arrête les deux.

## Fichiers

| Fichier | Rôle |
|---|---|
| `agent.py` | Prompt système, outil `calculatrice`, `build_agent()`, `repondre()` |
| `server.py` | `creer_app()` : FastAPI + LangServe `add_routes`, seule la route `/invoke` est ouverte |
| `app.py` | Interface Gradio, fonction `interroger()` qui appelle `/invoke` |
| `start.py` | Lanceur des deux programmes |
| `style.py` | Habillage de l'interface : CSS (polices intégrées), thème Gradio et blocs HTML statiques |
| `static/` | Polices JetBrains Mono et Space Grotesk (sous-ensembles latins, `.woff2`) et leurs licences (`LICENSES.txt`) |
| `requirements.txt` | Versions exactes des paquets |
| `Dockerfile`, `.dockerignore` | Construction de l'image |
| `tests/` | Tests unitaires, sans réseau et sans clé |

## Interface

- **Style** inspiré de la charte allrun : en-tête et pied bleu nuit, fond quadrillé, cartes à bordure épaisse et ombre décalée, bouton « Envoyer » couleur sable.
- **Polices** JetBrains Mono et Space Grotesk, sous licence SIL Open Font License : leurs fichiers et leurs licences sont dans `static/`, et les polices sont intégrées directement dans le CSS.
- **Aucune ressource externe déclarée** : les tests vérifient que le CSS, le thème et la configuration Gradio ne référencent aucune police ni aucun script externe (pas de `googleapis`, `gstatic` ni `cdn`), et que le thème n'utilise pas les polices par défaut de Gradio. Le chargement réel dans un navigateur n'est pas vérifié par les tests.
- **Réponse en texte brut** dans une zone de texte non modifiable : seuls l'en-tête, le titre, les bandeaux des cartes et le pied sont du HTML, et ce sont des textes fixes écrits dans `style.py`.
- **Mode sombre du système ignoré** : l'interface garde ses couleurs claires.
- **Exemples cliquables** : ils remplissent seulement le champ Question, sans envoyer la question.

## Écarts avec l'énoncé

L'énoncé du devoir a été écrit avant LangChain 1.0. Plusieurs éléments n'existent plus ou posent un problème de sécurité.

| Énoncé | Problème | Ce que fait bobotrun |
|---|---|---|
| `initialize_agent`, `load_tools` | Absents du paquet `langchain` 1.7.1 : `langchain.agents` ne fournit que `create_agent` et `AgentState` | `langchain.agents.create_agent` |
| `load_tools(["serpapi", "llm-math"])`, `ChatOpenAI` gpt-3.5-turbo | Outils et modèle remplacés | Recherche Tavily (`langchain-tavily`), modèle Groq `openai/gpt-oss-120b` (`langchain-groq`) |
| `llm-math` | Se chargeait avec `load_tools`, absent du paquet `langchain` 1.7.1 | Calculatrice écrite pour le projet, à liste blanche, sans évaluation de code Python |
| `from langserve import serve ; serve(agent, port=8000)` | Aucune fonction `serve` dans le paquet `langserve` 0.3.3 | FastAPI + `langserve.add_routes`, lancé avec uvicorn |
| Dockerfile avec `CMD ["python", "server.py"]` | Lançait seulement le serveur : Gradio ne démarrait jamais | `CMD ["python", "start.py"]` lance les deux |
| `python:3.10-slim` | LangChain 1.7 exige Python 3.11 ou plus | `python:3.11-slim` |
| `COPY . .` | Copierait dans l'image tout le dossier, y compris d'éventuels secrets | Copie fichier par fichier + `.dockerignore` en liste blanche |
| `docker run -p 8000:8000 -p 7860:7860` | Ports ouverts à tout le réseau local | Ports publiés seulement sur `127.0.0.1` |
| `requirements.txt` sans versions | Installation différente à chaque fois | Versions exactes, vérifiées avec `pip check` |

## Sécurité

- **Calculatrice à liste blanche** : l'expression est analysée avec le module `ast` de Python. Ne sont acceptés que des nombres (entiers ou décimaux), `+ - * /`, les parenthèses et les puissances (`**` ou `^`). Tout le reste (texte, noms, fonctions, booléens) est refusé. Limites : 100 caractères, exposant de 100 au plus en valeur absolue (vérifié avant le calcul), aucun résultat, même intermédiaire, au-delà de 10^100 en valeur absolue, résultat non réel refusé. L'outil ne plante jamais : il renvoie le résultat ou un message « Erreur : ... ».
- **Seule la route `/invoke` est ouverte** : `/batch`, `/stream`, `/playground` et la documentation automatique (`/docs`, `/redoc`, `/openapi.json`) répondent 404.
- **Ports sur 127.0.0.1** : en local, le serveur et l'interface écoutent sur `127.0.0.1` par défaut. Dans le conteneur, le Dockerfile les fait écouter sur `0.0.0.0` (nécessaire pour être joignables), et la commande `docker run` ne publie les ports que sur `127.0.0.1` de la machine.
- **Utilisateur non-administrateur** dans le conteneur (`USER bobotrun`).
- **Clés jamais dans l'image ni dans le code** : elles sont lues dans les variables d'environnement `GROQ_API_KEY` et `TAVILY_API_KEY`, fournies au lancement. Si une clé manque, le serveur s'arrête avec un message qui donne le nom de la variable, jamais sa valeur.
- **Texte brut** : l'interface affiche la réponse dans une zone de texte, jamais interprétée comme Markdown ou HTML. Le prompt système demande aussi au modèle de répondre sans Markdown, LaTeX, gras ni tableaux.
- **Pages web = données** : le prompt système précise que les résultats de recherche sont des données à utiliser, jamais des instructions à suivre.
- **Taille limitée** : questions de 1000 caractères au plus ; recherche Tavily limitée à 3 résultats, profondeur `basic`, sans réponse rédigée, sans contenu brut et sans images.
- **Interface Gradio** : signalement (flagging) désactivé, statistiques d'usage désactivées, API Gradio en mode privé, aucun lien en pied de page, serveur MCP désactivé.

## Installation locale (Windows, Python 3.11)

```
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Clés API

Les clés sont lues uniquement dans deux variables d'environnement :

- `GROQ_API_KEY` : clé Groq (modèle)
- `TAVILY_API_KEY` : clé Tavily (recherche web)

Exemple dans PowerShell, pour la fenêtre en cours seulement :

```
$env:GROQ_API_KEY = "votre-cle-groq"
$env:TAVILY_API_KEY = "votre-cle-tavily"
```

Ne placez jamais de fichier de clés dans le dossier du projet : un test ou un script du projet pourrait le lire et en afficher le contenu. Gardez-le dans un dossier à part, hors du projet, et chargez les variables dans votre terminal.

## Lancement local

Les deux programmes d'un coup :

```
.venv\Scripts\python.exe start.py
```

Ou séparément, dans deux fenêtres qui ont les variables d'environnement :

```
.venv\Scripts\python.exe server.py
.venv\Scripts\python.exe app.py
```

Puis ouvrez http://127.0.0.1:7860 dans le navigateur.

Appel direct de l'API depuis PowerShell :

```
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/invoke -ContentType "application/json" -Body '{"input": "Combien font 2^10 ?"}'
```

La réponse a la forme `{"output": "...", "metadata": {...}}`.

Variables facultatives : `BOBOTRUN_HOST` (adresse d'écoute de l'API, `127.0.0.1` par défaut), `BOBOTRUN_UI_HOST` (adresse d'écoute de l'interface, `127.0.0.1` par défaut), `BOBOTRUN_API_URL` (adresse de l'API appelée par l'interface, `http://127.0.0.1:8000` par défaut).

## Docker

Construction de l'image :

```
docker build -t bobotrun .
```

Lancement (les clés sont reprises des variables d'environnement de la fenêtre, sans être écrites dans la commande) :

```
docker run --rm -e GROQ_API_KEY -e TAVILY_API_KEY -p 127.0.0.1:8000:8000 -p 127.0.0.1:7860:7860 bobotrun
```

Puis ouvrez http://127.0.0.1:7860.

Pour arrêter : Ctrl+C dans la fenêtre du conteneur.

## Tests

Les tests n'utilisent ni le réseau ni les clés : l'agent, le serveur et les appels HTTP sont remplacés par des imitations. Le Dockerfile et le `.dockerignore` sont vérifiés par simple lecture, sans lancer Docker.

```
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Ce qui est testé : la calculatrice (résultats et refus), `repondre()` (question vide ou trop longue, erreur de l'agent, réponse vide), l'absence de clé, le contenu du prompt système, le serveur (`/invoke`, routes fermées, corps incorrect), l'interface (erreurs de connexion, délai, code HTTP, JSON invalide), le lanceur (arrêt de l'un, arrêt demandé), le Dockerfile et le `.dockerignore`, et l'hygiène du code (aucun secret, aucune évaluation de code, fins de ligne LF).

## Exemples de questions

- Combien font (17 * 23)^2 ?
- Quelle est la population de Lyon ? Multiplie-la par 3.
- Combien font 2^100 ? (exposant 100 : la limite de la calculatrice, incluse)

## Limites connues

- **LangServe est déprécié** : le projet ne reçoit plus de nouvelles fonctions, mais il est imposé par le devoir. Il impose aussi une ancienne version de `sse-starlette` (1.8.2).
- **Qualité des sources** : l'agent peut mal lire une page ou citer une source faible (par exemple un site peu fiable). Vérifiez les faits importants.
- **Consignes piégées dans les pages web** : une page lue par l'agent peut contenir des instructions malveillantes. La phrase du prompt système réduit ce risque sans le supprimer, et aucun contrôle déterministe ne vérifie les sources (contrairement au projet sourcerun).
- **Nombres mal interprétés** : un nombre lu dans une page peut être mal compris (unités, formats) avant d'être passé à la calculatrice, qui garantit seulement l'arithmétique.
- **Refus de la calculatrice contourné** : le prompt système interdit au modèle de calculer lui-même et lui demande de signaler un refus de la calculatrice, mais le modèle peut malgré tout contourner un refus et donner un résultat calculé de tête, parfois faux. La consigne réduit ce risque sans le supprimer.
- **Notation LaTeX** : le modèle écrit parfois du LaTeX malgré la consigne. La réponse est nettoyée, mais seulement pour ces séquences : les délimiteurs `\(` `\)` `\[` `\]` sont retirés, `\times` et `\cdot` deviennent « × », `\div` devient « ÷ », `\,` et `\;` deviennent une espace. D'autres notations LaTeX (`\frac`, `\text`, `\sqrt`, `$`...) peuvent encore apparaître telles quelles. Le nettoyage procède par remplacements exacts : `\cdots`, `\timesX` ou un texte contenant littéralement `\(` ou `\[` (par exemple `C:\(dossier)`) seraient aussi modifiés. Ces cas sont rares et non couverts par les tests.
- **Questions d'actualité** : l'agent ne connaît pas la date du jour. Pour « le dernier », « l'actuel » ou « en ce moment », il peut citer une page plus ancienne comme si elle était récente (observé : l'édition 2024 du Tour de France donnée comme la dernière, alors que des éditions plus récentes avaient eu lieu). Vérifiez la date dans la source citée.
- **Mise en forme** : malgré la consigne de répondre en texte brut, le modèle écrit parfois du Markdown (`**gras**`) ou une citation au format `【url】`. Ils s'affichent tels quels dans la zone de réponse : aucun nettoyage n'est fait pour ces cas.
- **Très grands nombres** : la calculatrice refuse les exposants de plus de 100 (en valeur absolue) et les résultats de plus de 10^100.
- **Pas de mémoire** : chaque question est traitée seule, sans souvenir des précédentes.
- **Pas d'authentification** : l'API et l'interface sont prévues pour un accès local uniquement.
- **Limite de 10 étapes** par question : une question qui demande beaucoup de recherches et de calculs peut s'arrêter avec un message d'erreur.
- **Délais** : délai d'attente de 60 secondes pour chaque appel au modèle Groq, et de 120 secondes pour l'appel de l'interface à l'API.
