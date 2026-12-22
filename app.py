"""Interface web bobotrun (Gradio) : envoie la question au serveur et affiche la reponse.

La reponse est affichee en texte brut dans une zone de texte non modifiable
(jamais interpretee comme Markdown ou HTML). L'habillage statique vient de style.py.
"""

import os

# Desactive l'envoi de statistiques de Gradio avant son import.
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr  # noqa: E402
import requests  # noqa: E402

import style  # noqa: E402

API_URL = os.environ.get("BOBOTRUN_API_URL", "http://127.0.0.1:8000")
DELAI_SECONDES = 120
PORT_UI = 7860
LONGUEUR_MAX_QUESTION = 1000
EXEMPLES = [
    ["Combien font (17 * 23)^2 ?"],
    ["Quelle est la population de Lyon ? Multiplie-la par 3."],
    ["Combien font 2^101 ?"],
]


def interroger(question):
    """Envoie la question a /invoke et renvoie toujours un texte."""
    if not isinstance(question, str) or not question.strip():
        return "Erreur : la question est vide."
    try:
        reponse = requests.post(
            API_URL + "/invoke",
            json={"input": question},
            timeout=DELAI_SECONDES,
        )
        reponse.raise_for_status()
        donnees = reponse.json()
        sortie = donnees["output"]
    except requests.exceptions.Timeout:
        return "Erreur : le serveur a mis trop de temps à répondre."
    except requests.exceptions.ConnectionError:
        return "Erreur : impossible de joindre le serveur (est-il lancé ?)."
    except requests.exceptions.HTTPError as erreur:
        code = erreur.response.status_code if erreur.response is not None else "inconnu"
        return f"Erreur : le serveur a répondu avec le code HTTP {code}."
    except ValueError:
        return "Erreur : la réponse du serveur n'est pas du JSON valide."
    except (KeyError, TypeError):
        return "Erreur : la réponse du serveur ne contient pas de champ « output »."
    except requests.exceptions.RequestException:
        return "Erreur : la requête vers le serveur a échoué."
    if sortie is None:
        return "Erreur : la réponse du serveur est vide."
    return str(sortie)


def creer_interface():
    """Construit l'interface Gradio (sans la lancer)."""
    with gr.Blocks(title="bobotrun", analytics_enabled=False) as demo:
        style.entete()
        style.hero()

        with gr.Column(elem_classes=["bobot-carte"]):
            style.bandeau_question()
            with gr.Column(elem_classes=["bobot-carte-corps"]):
                question = gr.Textbox(
                    lines=2,
                    max_length=LONGUEUR_MAX_QUESTION,
                    label="Question",
                    show_label=False,
                    placeholder="Posez une question (recherche web ou calcul)…",
                    elem_id="bobot-question",
                )
                envoyer = gr.Button("Envoyer →", variant="primary", elem_id="bobot-envoyer")
                # Les exemples remplissent seulement le champ, sans lancer de requete.
                gr.Examples(
                    examples=EXEMPLES,
                    inputs=[question],
                    cache_examples=False,
                    run_on_click=False,
                    label="Exemples",
                    elem_id="bobot-exemples",
                    api_visibility="private",
                )

        with gr.Column(elem_classes=["bobot-carte"]):
            style.bandeau_reponse()
            with gr.Column(elem_classes=["bobot-carte-corps"]):
                reponse = gr.Textbox(
                    label="Réponse",
                    show_label=False,
                    type="text",
                    lines=6,
                    interactive=False,
                    buttons=[],
                    elem_id="bobot-reponse",
                )

        style.pied()

        envoyer.click(
            fn=interroger,
            inputs=question,
            outputs=reponse,
            api_visibility="private",
        )
    return demo


def options_lancement():
    """Parametres passes a launch() (dans Gradio 6, theme et css vont a launch)."""
    return {
        "server_name": os.environ.get("BOBOTRUN_UI_HOST", "127.0.0.1"),
        "server_port": PORT_UI,
        "footer_links": [],
        "mcp_server": False,
        "theme": style.THEME,
        "css": style.CSS,
    }


if __name__ == "__main__":
    creer_interface().launch(**options_lancement())
