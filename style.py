"""Style de l'interface bobotrun, inspire de la charte allrun.

Tout est STATIQUE : le CSS, le theme et les blocs HTML sont des chaines
litterales ou construites a l'import. Aucune donnee venue de l'utilisateur,
du modele ou du web ne passe par ce module.

Les deux polices (licence OFL, voir static/LICENSES.txt) sont integrees en
base64 dans le CSS : aucune police n'est chargee depuis l'exterieur.
"""

import base64
import os
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr  # noqa: E402

DOSSIER_STATIC = Path(__file__).resolve().parent / "static"

# Couleurs de la charte
BLEU_NUIT = "#02314D"
BLEU_CIEL = "#5F99A4"
SABLE = "#FFDFA6"
ROUGE = "#D71F27"
BLANC = "#FFFFFF"
TEXTE_SECONDAIRE = "#2E5468"

POLICE_MONO = "'JetBrains Mono', Consolas, monospace"
POLICE_TEXTE = "'Space Grotesk', system-ui, sans-serif"

# (famille, fichier, plage de graisse de la police variable)
POLICES = [
    ("JetBrains Mono", "JetBrainsMono-latin.woff2", "400 800"),
    ("Space Grotesk", "SpaceGrotesk-latin.woff2", "400 700"),
]


def _font_face(famille, fichier, graisses):
    donnees = base64.b64encode((DOSSIER_STATIC / fichier).read_bytes()).decode("ascii")
    return (
        "@font-face {"
        f"font-family: '{famille}';"
        "font-style: normal;"
        f"font-weight: {graisses};"
        "font-display: swap;"
        f"src: url(data:font/woff2;base64,{donnees}) format('woff2');"
        "}\n"
    )


CSS_POLICES = "".join(_font_face(*police) for police in POLICES)

CSS_REGLES = f"""
:root, .dark {{ color-scheme: light; }}
html, body {{ overflow-x: hidden !important; }}
body, .dark body, gradio-app, .gradio-container, .dark .gradio-container {{
  background: {BLANC} !important;
  color: {BLEU_NUIT} !important;
}}

/* Conteneur : toute la largeur de la fenetre (les bandes vont jusqu'aux bords).
   Le contenu est limite a 1100 px par .bobot-interieur et .bobot-carte. */
.gradio-container {{
  box-sizing: border-box !important;
  width: 100% !important;
  max-width: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  overflow-x: hidden !important;
  font-family: {POLICE_TEXTE} !important;
}}
.gradio-container .main, .gradio-container .contain {{
  max-width: 100% !important;
  padding-left: 0 !important;
  padding-right: 0 !important;
}}
.bobot-bloc {{
  box-sizing: border-box !important;
  width: 100% !important;
  max-width: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
}}
.bobot-interieur {{
  box-sizing: border-box; width: 100%; max-width: 1100px;
  margin: 0 auto; padding: 0 32px;
}}

/* Logotype : couleurs explicites, independantes du theme Gradio */
.bobot-bloc .bobot-logo {{
  display: inline-flex; align-items: center; gap: 3px;
  font-family: {POLICE_MONO}; font-weight: 800; font-size: 28px; line-height: 1;
  letter-spacing: -0.04em; white-space: nowrap;
  color: {BLANC} !important;
}}
.bobot-bloc .bobot-logo .bobot-logo-mot {{
  color: {BLANC} !important;
}}
.bobot-bloc .bobot-logo .bobot-run {{
  background: {ROUGE} !important; color: {BLANC} !important;
  border-radius: 999px; padding: 2px 9px 3px; line-height: 1.1;
}}

/* En-tete (bande bleu nuit sur toute la largeur) */
.bobot-bloc .bobot-entete {{
  box-sizing: border-box; width: 100%; height: 84px;
  background: {BLEU_NUIT} !important;
}}
.bobot-bloc .bobot-entete .bobot-interieur {{
  height: 100%; display: flex; align-items: center;
  justify-content: space-between; gap: 24px;
}}
.bobot-bloc .bobot-entete .bobot-entete-libelle {{
  font-family: {POLICE_MONO}; font-size: 13px; font-weight: 500;
  letter-spacing: 0.02em; color: {BLANC} !important;
}}
.bobot-bloc .bobot-entete .bobot-entete-droite {{
  display: flex; align-items: center; flex-wrap: wrap; gap: 20px;
}}
.bobot-bloc .bobot-entete a.bobot-deconnexion {{
  font-family: {POLICE_MONO}; font-size: 13px; font-weight: 700;
  color: {SABLE} !important; text-decoration: underline;
  text-underline-offset: 3px;
}}
.bobot-bloc .bobot-entete a.bobot-deconnexion:hover {{
  color: {BLANC} !important;
}}

/* Hero (fond quadrille sur toute la largeur) */
.bobot-bloc .bobot-hero {{
  box-sizing: border-box; width: 100%;
  background-color: {BLANC};
  background-image:
    linear-gradient(rgba(2,49,77,.06) 1px, transparent 1px),
    linear-gradient(90deg, rgba(2,49,77,.06) 1px, transparent 1px);
  background-size: 40px 40px;
}}
.bobot-bloc .bobot-hero .bobot-interieur {{
  padding-top: 64px; padding-bottom: 56px;
  display: flex; flex-direction: column; gap: 24px;
}}
.bobot-bloc .bobot-etiquette {{
  align-self: flex-start; display: inline-flex; align-items: center;
  height: 34px; box-sizing: border-box; padding: 0 12px;
  background: {BLEU_CIEL} !important; color: {BLANC} !important;
  border: 2.5px solid {BLEU_NUIT}; border-radius: 6px;
  transform: rotate(-2deg); box-shadow: 3px 3px 0 {BLEU_NUIT};
  font-family: {POLICE_MONO}; font-size: 13px; font-weight: 700;
  letter-spacing: 0.06em; text-transform: uppercase;
}}
.bobot-bloc .bobot-hero h1.bobot-titre {{
  margin: 0 !important; padding: 0 !important;
  font-family: {POLICE_TEXTE} !important; font-weight: 700 !important;
  font-size: 56px !important; line-height: 1.08 !important;
  letter-spacing: -0.04em !important; color: {BLEU_NUIT} !important;
  overflow-wrap: break-word;
}}
.bobot-bloc .bobot-surligne {{
  display: inline-block; padding: 0 10px;
  background: {SABLE} !important; color: {BLEU_NUIT} !important;
  border: 2.5px solid {BLEU_NUIT}; border-radius: 6px;
  transform: rotate(-1.5deg); box-shadow: 5px 5px 0 {BLEU_NUIT};
}}
.bobot-bloc .bobot-hero p.bobot-soustitre {{
  margin: 0 !important; max-width: 740px;
  font-family: {POLICE_TEXTE} !important; font-size: 18px !important;
  line-height: 1.6 !important; color: {TEXTE_SECONDAIRE} !important;
}}

/* Cartes : jamais plus larges que la page, marge >= ombre (7 px) */
.bobot-carte {{
  box-sizing: border-box !important;
  width: calc(100% - 64px) !important;
  max-width: 1036px !important;
  min-width: 0 !important;
  margin: 0 auto 36px !important;
  padding: 0 !important; gap: 0 !important;
  background: {BLANC} !important;
  border: 2.5px solid {BLEU_NUIT} !important; border-radius: 8px !important;
  box-shadow: 7px 7px 0 {BLEU_NUIT} !important; overflow: hidden;
  flex: 0 0 auto !important;
}}
.bobot-carte-corps {{
  box-sizing: border-box !important; min-width: 0 !important; max-width: 100% !important;
  padding: 24px !important; gap: 18px !important; background: {BLANC} !important;
}}
.bobot-bloc .bobot-bandeau {{
  box-sizing: border-box; width: 100%; height: 42px; padding: 0 16px;
  display: flex; align-items: center;
  background: {BLEU_NUIT} !important; color: {BLANC} !important;
  font-family: {POLICE_MONO}; font-size: 13px; font-weight: 700;
  letter-spacing: 0.06em; text-transform: uppercase;
}}

/* Champs de texte */
#bobot-question textarea, #bobot-reponse textarea,
#bobot-admin-parcours textarea, #bobot-admin-usage textarea {{
  box-sizing: border-box !important; max-width: 100% !important;
  font-family: {POLICE_TEXTE} !important; font-size: 17px !important;
  color: {BLEU_NUIT} !important; background: {BLANC} !important;
  border: 2.5px solid {BLEU_NUIT} !important; border-radius: 6px !important;
}}
#bobot-reponse textarea {{
  line-height: 1.55 !important; min-height: 160px !important;
}}
#bobot-admin-parcours textarea, #bobot-admin-usage textarea {{
  font-family: {POLICE_MONO} !important; font-size: 13px !important;
  line-height: 1.5 !important;
}}

/* Bouton Envoyer */
#bobot-envoyer {{
  box-sizing: border-box !important; max-width: 100% !important;
  height: 52px !important; min-height: 52px !important;
  background: {SABLE} !important; color: {BLEU_NUIT} !important;
  border: 2.5px solid {BLEU_NUIT} !important; border-radius: 6px !important;
  box-shadow: 4px 4px 0 {BLEU_NUIT} !important;
  font-family: {POLICE_MONO} !important; font-weight: 800 !important;
  font-size: 15px !important; letter-spacing: 0.04em; text-transform: uppercase;
  transition: transform .08s ease, box-shadow .08s ease;
}}
#bobot-envoyer:hover {{
  transform: translate(2px, 2px);
  box-shadow: 2px 2px 0 {BLEU_NUIT} !important;
}}

/* Exemples en pastilles.
   Espace sous les pastilles : ombre (2 px) + decalage au survol (2 px)
   + marge confortable (8 px) = 12 px. Il est donne a la rangee des pastilles
   ET au bloc, et le bloc laisse deborder son contenu (overflow visible), pour
   que ni le bas des pastilles ni leur ombre ne soient coupes, quel que soit
   le conteneur qui coupe ce qui depasse. */
#bobot-exemples {{
  max-width: 100% !important; min-width: 0 !important;
  overflow: visible !important; padding-bottom: 4px !important;
}}
#bobot-exemples .gallery {{
  overflow: visible !important;
  padding: 0 4px 12px 0 !important;
}}
#bobot-exemples button {{
  background: {BLANC} !important; color: {BLEU_NUIT} !important;
  border: 2px solid {BLEU_NUIT} !important; border-radius: 999px !important;
  padding: 6px 14px !important; box-shadow: 2px 2px 0 {BLEU_NUIT} !important;
  font-family: {POLICE_TEXTE} !important; font-size: 14px !important;
  white-space: normal !important; max-width: 100% !important;
  transition: transform .08s ease, box-shadow .08s ease;
}}
#bobot-exemples button:hover {{
  transform: translate(2px, 2px);
  box-shadow: 0 0 0 {BLEU_NUIT} !important;
}}

/* Focus clavier visible */
.gradio-container :focus-visible {{
  outline: 3px solid {BLEU_NUIT} !important;
  outline-offset: 2px !important;
}}

/* Barre de progression */
.progress-bar, .eta-bar, .progress-level-inner {{
  background: {BLEU_CIEL} !important;
}}

/* Pied de page (bande bleu nuit sur toute la largeur) */
.bobot-bloc .bobot-pied {{
  box-sizing: border-box; width: 100%;
  background: {BLEU_NUIT} !important;
}}
.bobot-bloc .bobot-pied .bobot-interieur {{
  padding-top: 36px; padding-bottom: 36px;
  display: flex; align-items: flex-start; justify-content: space-between; gap: 24px;
}}
.bobot-bloc .bobot-pied .bobot-pied-gauche {{
  display: flex; flex-direction: column; gap: 12px;
}}
.bobot-bloc .bobot-pied .bobot-pied-avert {{
  font-family: {POLICE_TEXTE}; font-size: 15px; color: {SABLE} !important;
}}
.bobot-bloc .bobot-pied .bobot-pied-droits {{
  font-family: {POLICE_MONO}; font-size: 13px; letter-spacing: 0.04em;
  color: #C9DAE3 !important;
}}
.bobot-bloc .bobot-pied .bobot-pied-journal {{
  font-family: {POLICE_TEXTE}; font-size: 14px; color: #C9DAE3 !important;
}}

/* Ecrans etroits : tout s'empile */
@media (max-width: 900px) {{
  .bobot-bloc .bobot-entete {{ height: auto; }}
  .bobot-bloc .bobot-entete .bobot-interieur,
  .bobot-bloc .bobot-pied .bobot-interieur {{
    flex-direction: column; align-items: flex-start; gap: 12px;
    padding-top: 20px; padding-bottom: 20px;
  }}
  .bobot-interieur {{ padding-left: 16px; padding-right: 16px; }}
  .bobot-bloc .bobot-hero .bobot-interieur {{ padding-top: 40px; padding-bottom: 36px; }}
  .bobot-bloc .bobot-hero h1.bobot-titre {{ font-size: 38px !important; }}
  .bobot-carte {{ width: calc(100% - 32px) !important; margin-bottom: 28px !important; }}
}}
@media (max-width: 600px) {{
  .bobot-bloc .bobot-hero h1.bobot-titre {{ font-size: 30px !important; }}
  .bobot-bloc .bobot-logo {{ font-size: 24px; }}
}}
"""

CSS = CSS_POLICES + CSS_REGLES

# --------------------------------------------------------------------------
# Blocs HTML statiques (chaines litterales, aucune donnee dynamique)
# --------------------------------------------------------------------------

LOGO_HTML = (
    '<span class="bobot-logo" aria-label="bobotrun">'
    '<span class="bobot-logo-mot">bobot</span><span class="bobot-run">run</span></span>'
)

_ENTETE_DEBUT = '<header class="bobot-entete"><div class="bobot-interieur">' + LOGO_HTML
_ENTETE_LIBELLE = '<span class="bobot-entete-libelle">recherche web + calculatrice</span>'
_ENTETE_FIN = "</div></header>"

ENTETE_HTML = _ENTETE_DEBUT + _ENTETE_LIBELLE + _ENTETE_FIN

# Seul lien de l'interface : relatif et interne, vers la route de deconnexion
# fournie par Gradio (GET /logout : cookies effaces, jetons de l'utilisateur
# retires de la memoire du serveur, retour a la racine donc a l'ecran de
# connexion). Pas de script : un simple lien. Affiche seulement si la
# connexion est activee.
ROUTE_DECONNEXION = "logout"
LIEN_DECONNEXION_HTML = (
    '<a class="bobot-deconnexion" href="' + ROUTE_DECONNEXION + '">Se déconnecter</a>'
)
ENTETE_CONNEXION_HTML = (
    _ENTETE_DEBUT
    + '<span class="bobot-entete-droite">'
    + _ENTETE_LIBELLE
    + LIEN_DECONNEXION_HTML
    + "</span>"
    + _ENTETE_FIN
)

HERO_HTML = (
    '<section class="bobot-hero"><div class="bobot-interieur">'
    '<span class="bobot-etiquette">Agent IA · LangChain</span>'
    '<h1 class="bobot-titre">Posez une question. Il cherche, il '
    '<span class="bobot-surligne">calcule</span>.</h1>'
    '<p class="bobot-soustitre">bobotrun cherche sur le web avec Tavily et fait ses '
    "calculs avec une calculatrice sûre. Vérifiez toujours les faits importants.</p>"
    "</div></section>"
)

BANDEAU_QUESTION_HTML = '<div class="bobot-bandeau">01 / Question</div>'
BANDEAU_REPONSE_HTML = '<div class="bobot-bandeau">02 / Réponse</div>'
BANDEAU_ADMIN_HTML = '<div class="bobot-bandeau">03 / Administration</div>'

_PIED_DEBUT = (
    '<footer class="bobot-pied"><div class="bobot-interieur">'
    '<div class="bobot-pied-gauche">'
    + LOGO_HTML
    + '<span class="bobot-pied-avert">Réponse générée par un modèle de langage : '
    "elle peut contenir des erreurs.</span>"
)
_PIED_FIN = (
    "</div>"
    '<span class="bobot-pied-droits">© 2026 bobotrun</span>'
    "</div></footer>"
)
PHRASE_JOURNAL = "Les questions sont enregistrées pendant 30 jours."

PIED_HTML = _PIED_DEBUT + _PIED_FIN
# Second texte statique : pied de page quand les journaux sont actives.
PIED_JOURNAL_HTML = (
    _PIED_DEBUT + '<span class="bobot-pied-journal">' + PHRASE_JOURNAL + "</span>" + _PIED_FIN
)

BLOCS_HTML = [
    ENTETE_HTML,
    ENTETE_CONNEXION_HTML,
    HERO_HTML,
    BANDEAU_QUESTION_HTML,
    BANDEAU_REPONSE_HTML,
    BANDEAU_ADMIN_HTML,
    PIED_HTML,
    PIED_JOURNAL_HTML,
]


def _bloc(html):
    # js_on_load=None : aucun script attache au bloc (Gradio en met un par defaut).
    # Classe bobot-bloc : prefixe des selecteurs CSS, plus specifiques que le theme.
    return gr.HTML(
        html, js_on_load=None, container=False, padding=False, elem_classes=["bobot-bloc"]
    )


def entete(deconnexion=False):
    return _bloc(ENTETE_CONNEXION_HTML if deconnexion else ENTETE_HTML)


def hero():
    return _bloc(HERO_HTML)


def bandeau_question():
    return _bloc(BANDEAU_QUESTION_HTML)


def bandeau_reponse():
    return _bloc(BANDEAU_REPONSE_HTML)


def bandeau_admin():
    return _bloc(BANDEAU_ADMIN_HTML)


def pied(journal_actif=False):
    return _bloc(PIED_JOURNAL_HTML if journal_actif else PIED_HTML)


# --------------------------------------------------------------------------
# Theme Gradio : polices en simples chaines (aucune police Google chargee),
# couleurs claires forcees aussi en mode sombre.
# --------------------------------------------------------------------------

def creer_theme():
    theme = gr.themes.Base(
        font=["Space Grotesk", "system-ui", "sans-serif"],
        font_mono=["JetBrains Mono", "Consolas", "monospace"],
    )
    theme.set(
        body_background_fill=BLANC,
        body_text_color=BLEU_NUIT,
        body_text_color_subdued=TEXTE_SECONDAIRE,
        background_fill_primary=BLANC,
        background_fill_secondary=BLANC,
        block_background_fill=BLANC,
        block_border_width="0px",
        block_border_color=BLEU_NUIT,
        block_shadow="none",
        block_radius="6px",
        block_label_text_color=BLEU_NUIT,
        block_title_text_color=BLEU_NUIT,
        panel_background_fill=BLANC,
        panel_border_width="0px",
        shadow_drop="none",
        layout_gap="16px",
        input_background_fill=BLANC,
        input_background_fill_focus=BLANC,
        input_border_color=BLEU_NUIT,
        input_border_color_focus=BLEU_NUIT,
        input_border_width="2.5px",
        input_radius="6px",
        input_shadow="none",
        input_shadow_focus="none",
        input_placeholder_color="#5C7A8A",
        border_color_primary=BLEU_NUIT,
        border_color_accent=BLEU_NUIT,
        color_accent=BLEU_CIEL,
        color_accent_soft=SABLE,
        loader_color=BLEU_CIEL,
        slider_color=BLEU_CIEL,
        stat_background_fill=BLEU_CIEL,
        button_primary_background_fill=SABLE,
        button_primary_background_fill_hover=SABLE,
        button_primary_text_color=BLEU_NUIT,
        button_primary_text_color_hover=BLEU_NUIT,
        button_primary_border_color=BLEU_NUIT,
        button_primary_border_color_hover=BLEU_NUIT,
        button_primary_shadow=f"4px 4px 0 {BLEU_NUIT}",
        button_primary_shadow_hover=f"2px 2px 0 {BLEU_NUIT}",
        button_secondary_background_fill=BLANC,
        button_secondary_background_fill_hover=BLANC,
        button_secondary_text_color=BLEU_NUIT,
        button_secondary_text_color_hover=BLEU_NUIT,
        button_secondary_border_color=BLEU_NUIT,
        button_secondary_border_color_hover=BLEU_NUIT,
        link_text_color=BLEU_NUIT,
        link_text_color_hover=BLEU_NUIT,
        link_text_color_visited=BLEU_NUIT,
        link_text_color_active=BLEU_NUIT,
    )
    # Mode sombre = mode clair : chaque variable sombre recoit une copie de la
    # valeur claire. (None est refuse par Gradio quand il construit sa
    # configuration au lancement : body_background_fill_dark doit etre un texte.)
    for nom in list(vars(theme)):
        if nom.endswith("_dark"):
            setattr(theme, nom, getattr(theme, nom[: -len("_dark")]))
    return theme


THEME = creer_theme()
