"""Interface web bobotrun (Gradio) : envoie la question au serveur et affiche la reponse.

La reponse est affichee en texte brut dans une zone de texte non modifiable
(jamais interpretee comme Markdown ou HTML). L'habillage statique vient de style.py.

Par defaut (aucune variable definie) : pas de connexion, pas de journal, pas de
limite. Variables optionnelles (lues au lancement, jamais affichees) :
- BOBOTRUN_USER_PASSWORD et BOBOTRUN_ADMIN_PASSWORD : connexion « prof » et « admin » ;
- BOBOTRUN_USER_DAILY_LIMIT : questions par 24 h pour « prof » (15 par defaut) ;
- BOBOTRUN_DATA_DIR : dossier des journaux (usage.jsonl ecrit ici, trace.jsonl lu ici).
"""

import hmac
import math
import os
import re
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

# Desactive l'envoi de statistiques de Gradio avant son import.
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr  # noqa: E402
import requests  # noqa: E402

import style  # noqa: E402
from agent import (  # noqa: E402
    FICHIER_TRACE,
    FICHIER_USAGE,
    MAX_QUESTION_JOURNAL,
    VARIABLE_DOSSIER_DONNEES,
    JournalJsonl,
    horodatage_utc,
    lire_horodatage,
    tronquer,
)

API_URL = os.environ.get("BOBOTRUN_API_URL", "http://127.0.0.1:8000")
DELAI_SECONDES = 120
PORT_UI = 7860
LONGUEUR_MAX_QUESTION = 1000
EXEMPLES = [
    ["Combien font (17 * 23)^2 ?"],
    ["Quelle est la population de Lyon ? Multiplie-la par 3."],
    ["Combien font 2^100 ?"],
]

# Connexion et limite
VARIABLE_MDP_UTILISATEUR = "BOBOTRUN_USER_PASSWORD"
VARIABLE_MDP_ADMIN = "BOBOTRUN_ADMIN_PASSWORD"
VARIABLE_LIMITE = "BOBOTRUN_USER_DAILY_LIMIT"
COMPTE_UTILISATEUR = "prof"
COMPTE_ADMIN = "admin"
LONGUEUR_MIN_MOT_DE_PASSE = 16
LIMITE_PAR_DEFAUT = 15
LIMITE_MIN = 1
LIMITE_MAX = 1000
FENETRE_SECONDES = 24 * 3600
ROLE_ADMIN = "admin"
ROLE_UTILISATEUR = "user"

# Carte d'administration
NB_PARCOURS_AFFICHES = 20
NB_USAGES_AFFICHES = 50
JOURNAL_DESACTIVE = "Journal désactivé"


# --------------------------------------------------------------------------
# Configuration (lue une fois au lancement ; echec ferme, sans afficher de valeur)
# --------------------------------------------------------------------------

class ErreurConfiguration(Exception):
    """Configuration invalide : le message ne contient jamais la valeur d'une variable."""


@dataclass(frozen=True)
class Configuration:
    # repr=False : les mots de passe n'apparaissent jamais dans un affichage de l'objet.
    mots_de_passe: dict = field(default=None, repr=False, compare=False)
    limite: int = LIMITE_PAR_DEFAUT
    dossier_donnees: str = None

    @property
    def connexion_active(self):
        return self.mots_de_passe is not None


def _lire_limite(environ):
    valeur = environ.get(VARIABLE_LIMITE)
    if valeur is None:
        return LIMITE_PAR_DEFAUT
    texte = valeur.strip()
    if not re.fullmatch(r"[0-9]{1,4}", texte) or not LIMITE_MIN <= int(texte) <= LIMITE_MAX:
        raise ErreurConfiguration(
            f"{VARIABLE_LIMITE} doit être un nombre entier de {LIMITE_MIN} à {LIMITE_MAX}."
        )
    return int(texte)


def lire_configuration(environ=None):
    """Lit les variables d'environnement. Leve ErreurConfiguration si elles sont incoherentes."""
    environ = os.environ if environ is None else environ
    mdp_utilisateur = environ.get(VARIABLE_MDP_UTILISATEUR)
    mdp_admin = environ.get(VARIABLE_MDP_ADMIN)
    limite = _lire_limite(environ)
    dossier = environ.get(VARIABLE_DOSSIER_DONNEES) or None

    if mdp_utilisateur is None and mdp_admin is None:
        return Configuration(mots_de_passe=None, limite=limite, dossier_donnees=dossier)
    if mdp_utilisateur is None or mdp_admin is None:
        raise ErreurConfiguration(
            f"{VARIABLE_MDP_UTILISATEUR} et {VARIABLE_MDP_ADMIN} doivent être définies "
            "toutes les deux (connexion activée) ou aucune des deux (sans connexion)."
        )
    for nom, valeur in ((VARIABLE_MDP_UTILISATEUR, mdp_utilisateur), (VARIABLE_MDP_ADMIN, mdp_admin)):
        if len(valeur) < LONGUEUR_MIN_MOT_DE_PASSE:
            raise ErreurConfiguration(
                f"{nom} doit contenir au moins {LONGUEUR_MIN_MOT_DE_PASSE} caractères."
            )
    return Configuration(
        mots_de_passe={COMPTE_UTILISATEUR: mdp_utilisateur, COMPTE_ADMIN: mdp_admin},
        limite=limite,
        dossier_donnees=dossier,
    )


def creer_verification(mots_de_passe):
    """Fonction (utilisateur, mot de passe) -> bool pour launch(auth=...).

    Les quatre comparaisons hmac.compare_digest sont toujours evaluees (operateur &,
    sans court-circuit). Le mot de passe saisi n'est ni journalise ni affiche.
    """
    attendus = {nom: mdp.encode("utf-8") for nom, mdp in mots_de_passe.items()}
    nom_utilisateur = COMPTE_UTILISATEUR.encode("utf-8")
    nom_admin = COMPTE_ADMIN.encode("utf-8")

    def verifier(utilisateur, mot_de_passe):
        try:
            saisi_nom = str(utilisateur).encode("utf-8")
            saisi_mdp = str(mot_de_passe).encode("utf-8")
        except Exception:
            return False
        ok_utilisateur = hmac.compare_digest(saisi_nom, nom_utilisateur) & hmac.compare_digest(
            saisi_mdp, attendus[COMPTE_UTILISATEUR]
        )
        ok_admin = hmac.compare_digest(saisi_nom, nom_admin) & hmac.compare_digest(
            saisi_mdp, attendus[COMPTE_ADMIN]
        )
        return bool(ok_utilisateur | ok_admin)

    return verifier


def role(request):
    """« admin », « user » ou None, d'apres request.username (fourni par Gradio apres connexion)."""
    nom = getattr(request, "username", None) if request is not None else None
    if nom == COMPTE_ADMIN:
        return ROLE_ADMIN
    if nom == COMPTE_UTILISATEUR:
        return ROLE_UTILISATEUR
    return None


# --------------------------------------------------------------------------
# Limite quotidienne : fenetre glissante de 24 h, par utilisateur
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Reservation:
    acceptee: bool
    restantes: int
    attente_secondes: float
    instant: float


class Quota:
    """Compteur par utilisateur. Verifier et enregistrer se font sous le meme verrou."""

    def __init__(self, limite, horloge=time.time, fenetre=FENETRE_SECONDES):
        self.limite = limite
        self._horloge = horloge
        self._fenetre = fenetre
        self._verrou = threading.Lock()
        self._utilisations = {}

    def _purger(self, liste, maintenant):
        while liste and liste[0] <= maintenant - self._fenetre:
            liste.popleft()

    def reserver(self, utilisateur):
        """Accepte et enregistre la question si la limite n'est pas atteinte (operation atomique)."""
        with self._verrou:
            maintenant = self._horloge()
            liste = self._utilisations.setdefault(utilisateur, deque())
            self._purger(liste, maintenant)
            if len(liste) >= self.limite:
                attente = liste[0] + self._fenetre - maintenant
                return Reservation(False, 0, attente, maintenant)
            liste.append(maintenant)
            return Reservation(True, self.limite - len(liste), 0.0, maintenant)

    def utilisees(self, utilisateur):
        with self._verrou:
            liste = self._utilisations.get(utilisateur, deque())
            self._purger(liste, self._horloge())
            return len(liste)

    def charger(self, entrees):
        """Ajoute des (utilisateur, secondes) deja consommes (rechargement depuis le journal)."""
        with self._verrou:
            for utilisateur, instant in entrees:
                self._utilisations.setdefault(utilisateur, deque()).append(instant)
            maintenant = self._horloge()
            for utilisateur, liste in self._utilisations.items():
                trie = deque(sorted(liste))
                self._purger(trie, maintenant)
                self._utilisations[utilisateur] = trie


def message_limite(limite, attente_secondes):
    minutes = max(1, math.ceil(attente_secondes / 60))
    return (
        f"Limite atteinte : {limite} questions par 24 h. "
        f"Réessayez dans {minutes // 60} h {minutes % 60} min."
    )


def entrees_quota_depuis_usage(entrees, maintenant, fenetre=FENETRE_SECONDES):
    """(utilisateur, secondes) des questions « ok » ou « erreur » de « prof » dans la fenetre."""
    resultat = []
    for entree in entrees:
        if entree.get("utilisateur") != COMPTE_UTILISATEUR:
            continue
        if entree.get("statut") not in ("ok", "erreur"):
            continue
        instant = lire_horodatage(entree.get("horodatage"))
        if instant is None or instant <= maintenant - fenetre or instant > maintenant:
            continue
        resultat.append((COMPTE_UTILISATEUR, instant))
    return resultat


# --------------------------------------------------------------------------
# Etat de l'application (configuration, journaux, compteur)
# --------------------------------------------------------------------------

class Etat:
    def __init__(self, configuration=None, horloge=time.time, journal_usage=None, journal_trace=None):
        self.configuration = configuration or Configuration()
        self.horloge = horloge
        self.journal_usage = journal_usage  # ecrit par l'interface
        self.journal_trace = journal_trace  # ecrit par l'API, seulement lu ici
        self.quota = (
            Quota(self.configuration.limite, horloge) if self.configuration.connexion_active else None
        )

    @property
    def connexion_active(self):
        return self.configuration.connexion_active

    @property
    def journal_actif(self):
        return self.journal_usage is not None

    def journaliser_usage(self, utilisateur, question, instant, duree_ms, statut):
        """Une ligne dans usage.jsonl. Ne leve jamais d'exception."""
        if self.journal_usage is None:
            return
        try:
            self.journal_usage.ajouter({
                "horodatage": horodatage_utc(instant),
                "utilisateur": utilisateur,
                "question": tronquer(question, MAX_QUESTION_JOURNAL),
                "duree_ms": int(duree_ms),
                "statut": statut,
            })
        except Exception:
            pass


def construire_etat(configuration, horloge=time.time, sortie_erreur=None):
    """Etat de lancement : journaux si BOBOTRUN_DATA_DIR est definie, compteur recharge."""
    journal_usage = journal_trace = None
    if configuration.dossier_donnees:
        dossier = Path(configuration.dossier_donnees)
        journal_usage = JournalJsonl(dossier / FICHIER_USAGE, horloge, sortie_erreur)
        journal_usage.demarrer()
        journal_trace = JournalJsonl(dossier / FICHIER_TRACE, horloge, sortie_erreur)
    etat = Etat(configuration, horloge, journal_usage, journal_trace)
    if etat.quota is not None and journal_usage is not None:
        etat.quota.charger(entrees_quota_depuis_usage(journal_usage.lire(), horloge()))
    return etat


# Par defaut (import, tests) : sans connexion, sans journal, sans limite.
ETAT = Etat()


# --------------------------------------------------------------------------
# Question -> API
# --------------------------------------------------------------------------

def _appeler_api(question):
    """Envoie la question a /invoke et renvoie toujours un texte."""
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


def interroger(question, request: gr.Request = None):
    """Envoie la question a /invoke et renvoie toujours un texte.

    request (fourni par Gradio) sert seulement a connaitre l'utilisateur connecte.
    Sans connexion : comportement d'origine, sans limite.
    """
    etat = ETAT
    if not isinstance(question, str) or not question.strip():
        return "Erreur : la question est vide."

    utilisateur = getattr(request, "username", None) if request is not None else None
    reservation = None
    if etat.connexion_active:
        role_courant = role(request)
        if role_courant is None:
            return "Erreur : accès refusé (utilisateur non reconnu)."
        if len(question) > LONGUEUR_MAX_QUESTION:
            return "Erreur : la question est trop longue (maximum 1000 caractères)."
        if role_courant == ROLE_UTILISATEUR:
            # Verifie ET enregistre, sous verrou, AVANT tout appel a l'API.
            reservation = etat.quota.reserver(utilisateur)
            if not reservation.acceptee:
                etat.journaliser_usage(utilisateur, question, reservation.instant, 0, "limite")
                return message_limite(etat.quota.limite, reservation.attente_secondes)

    instant = reservation.instant if reservation is not None else etat.horloge()
    debut = time.monotonic()
    texte = _appeler_api(question)
    duree_ms = (time.monotonic() - debut) * 1000
    statut = "erreur" if texte.startswith("Erreur :") else "ok"
    etat.journaliser_usage(utilisateur, question, instant, duree_ms, statut)
    if reservation is not None:
        texte += f"\n\nQuestions restantes sur 24 h : {reservation.restantes}/{etat.quota.limite}"
    return texte


# --------------------------------------------------------------------------
# Carte d'administration (contenu renvoye seulement au role « admin »)
# --------------------------------------------------------------------------

def texte_parcours(etat):
    if etat.journal_trace is None:
        return JOURNAL_DESACTIVE
    entrees = etat.journal_trace.lire()[-NB_PARCOURS_AFFICHES:]
    if not entrees:
        return "Aucune question enregistrée."
    blocs = []
    for entree in reversed(entrees):
        entete = f"{entree.get('horodatage', '?')} · {entree.get('duree_ms', '?')} ms"
        if entree.get("erreur"):
            entete += f" · erreur {entree.get('erreur')}"
        lignes = [entete, f"Question : {entree.get('question', '')}"]
        etapes = entree.get("etapes")
        if isinstance(etapes, list):
            for etape in etapes:
                if not isinstance(etape, dict):
                    continue
                if "arguments" in etape:
                    lignes.append(f"  → {etape.get('outil', '?')} {etape.get('arguments', '')}")
                elif "resultat" in etape:
                    lignes.append(f"  ← {etape.get('outil', '?')} : {etape.get('resultat', '')}")
        else:
            lignes.append("  (étapes non disponibles)")
        lignes.append(f"Réponse : {entree.get('reponse', '')}")
        blocs.append("\n".join(lignes))
    return "\n\n".join(blocs)


def texte_usage(etat):
    entete = []
    if etat.quota is not None:
        entete.append(
            f"{COMPTE_UTILISATEUR} : {etat.quota.utilisees(COMPTE_UTILISATEUR)} utilisées / "
            f"{etat.quota.limite} sur les dernières 24 h"
        )
    if etat.journal_usage is None:
        corps = [JOURNAL_DESACTIVE]
    else:
        entrees = etat.journal_usage.lire()[-NB_USAGES_AFFICHES:]
        corps = [
            f"{e.get('horodatage', '?')} · {e.get('utilisateur') or '-'} · {e.get('statut', '?')}"
            f" · {e.get('duree_ms', '?')} ms · {e.get('question', '')}"
            for e in reversed(entrees)
        ] or ["Aucune utilisation enregistrée."]
    if entete:
        return "\n".join(entete) + "\n\n" + "\n".join(corps)
    return "\n".join(corps)


def contenu_admin(request: gr.Request = None):
    """(parcours, journal d'utilisation) pour l'admin ; deux chaines vides pour tout autre role."""
    if role(request) != ROLE_ADMIN:
        return "", ""
    etat = ETAT
    return texte_parcours(etat), texte_usage(etat)


def au_chargement(request: gr.Request = None):
    """Affiche la carte d'administration seulement pour l'admin."""
    parcours, usage = contenu_admin(request)
    return gr.Column(visible=role(request) == ROLE_ADMIN), parcours, usage


# --------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------

def creer_interface(connexion_active=False, journal_actif=False):
    """Construit l'interface Gradio (sans la lancer).

    La carte d'administration n'existe que si la connexion est activee ; elle est
    masquee et ses zones sont vides dans la configuration envoyee au navigateur.
    """
    with gr.Blocks(title="bobotrun", analytics_enabled=False) as demo:
        # Lien « Se deconnecter » (route /logout de Gradio) seulement avec connexion.
        style.entete(deconnexion=connexion_active)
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

        if connexion_active:
            with gr.Column(elem_classes=["bobot-carte"], visible=False, elem_id="bobot-admin") as carte_admin:
                style.bandeau_admin()
                with gr.Column(elem_classes=["bobot-carte-corps"]):
                    parcours = gr.Textbox(
                        value="",
                        label="Parcours des dernières questions",
                        type="text",
                        lines=12,
                        interactive=False,
                        buttons=[],
                        elem_id="bobot-admin-parcours",
                    )
                    usage = gr.Textbox(
                        value="",
                        label="Journal d'utilisation",
                        type="text",
                        lines=12,
                        interactive=False,
                        buttons=[],
                        elem_id="bobot-admin-usage",
                    )
                    actualiser = gr.Button("Actualiser", elem_id="bobot-admin-actualiser")

        style.pied(journal_actif)

        envoyer.click(
            fn=interroger,
            inputs=question,
            outputs=reponse,
            api_visibility="private",
        )
        if connexion_active:
            actualiser.click(
                fn=contenu_admin,
                inputs=None,
                outputs=[parcours, usage],
                api_visibility="private",
            )
            demo.load(
                fn=au_chargement,
                inputs=None,
                outputs=[carte_admin, parcours, usage],
                api_visibility="private",
            )
    return demo


def options_lancement(etat=None):
    """Parametres passes a launch() (dans Gradio 6, theme et css vont a launch)."""
    etat = ETAT if etat is None else etat
    options = {
        "server_name": os.environ.get("BOBOTRUN_UI_HOST", "127.0.0.1"),
        "server_port": PORT_UI,
        "footer_links": [],
        "mcp_server": False,
        "theme": style.THEME,
        "css": style.CSS,
    }
    if etat.connexion_active:
        options["auth"] = creer_verification(etat.configuration.mots_de_passe)
    return options


def main(environ=None):
    """Lance l'interface ; refuse de demarrer (code 2) si la configuration est invalide."""
    global ETAT
    try:
        configuration = lire_configuration(environ)
    except ErreurConfiguration as erreur:
        print(f"bobotrun : démarrage refusé : {erreur}", file=sys.stderr, flush=True)
        return 2
    ETAT = construire_etat(configuration)
    demo = creer_interface(connexion_active=ETAT.connexion_active, journal_actif=ETAT.journal_actif)
    demo.launch(**options_lancement(ETAT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
