"""Interface web bobotrun (Gradio) : envoie la question au serveur et affiche la reponse.

La reponse est affichee en texte brut (jamais interpretee comme Markdown ou HTML).
"""

import os

# Desactive l'envoi de statistiques de Gradio avant son import.
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr  # noqa: E402
import requests  # noqa: E402

API_URL = os.environ.get("BOBOTRUN_API_URL", "http://127.0.0.1:8000")
DELAI_SECONDES = 120
PORT_UI = 7860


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
    return gr.Interface(
        fn=interroger,
        inputs=gr.Textbox(
            lines=2,
            label="Question",
            placeholder="Posez une question (recherche web ou calcul)…",
        ),
        outputs=gr.Textbox(label="Réponse", type="text", interactive=False),
        title="bobotrun",
        flagging_mode="never",
        analytics_enabled=False,
        api_visibility="private",
    )


if __name__ == "__main__":
    creer_interface().launch(
        server_name=os.environ.get("BOBOTRUN_UI_HOST", "127.0.0.1"),
        server_port=PORT_UI,
        footer_links=[],
        mcp_server=False,
    )
