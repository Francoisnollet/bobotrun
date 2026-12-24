"""Tests du style et de l'interface Gradio (aucun reseau, aucun serveur lance)."""

import base64
import json
import re
import unittest
from pathlib import Path

import gradio as gr

import app
import style

RACINE = Path(__file__).resolve().parent.parent
DONNEES_POLICE = re.compile(r"data:font/woff2;base64,[A-Za-z0-9+/=]+")
ATTRIBUT_ON = re.compile(r"\son[a-z]+\s*=", re.IGNORECASE)
INTERDITS = ["http", "googleapis", "gstatic", "<script", "javascript:"]


def sans_polices(texte):
    """Retire les donnees base64 des polices (du binaire encode, sans signification)."""
    return DONNEES_POLICE.sub("data:font/woff2;base64,POLICE", texte)


def composant(demo, elem_id):
    for bloc in demo.blocks.values():
        if getattr(bloc, "elem_id", None) == elem_id:
            return bloc
    raise AssertionError(f"composant {elem_id} introuvable")


def config_comme_au_lancement(demo):
    """Applique theme et css comme le fait launch() (sans lancer de serveur)."""
    options = app.options_lancement()
    demo.theme = gr.utils.get_theme(options["theme"])
    demo.css = options["css"]
    demo.css_paths = []
    demo.js = None
    demo.head = None
    demo.head_paths = None
    demo._set_html_css_theme_variables()
    return demo.get_config_file()


class TestContenuStatique(unittest.TestCase):
    def test_css_et_html_sans_ressource_externe_ni_script(self):
        textes = {"CSS": sans_polices(style.CSS)}
        textes.update({f"HTML {i}": h for i, h in enumerate(style.BLOCS_HTML)})
        for nom, texte in textes.items():
            with self.subTest(bloc=nom):
                minuscule = texte.lower()
                for interdit in INTERDITS:
                    self.assertFalse(interdit in minuscule, f"{nom} : {interdit!r}")
                self.assertIsNone(ATTRIBUT_ON.search(texte), f"{nom} : attribut on...=")

    def test_toutes_les_url_du_css_sont_des_polices_integrees(self):
        urls = re.findall(r"url\(([^)]{0,40})", style.CSS)
        self.assertEqual(len(urls), 2)
        for debut in urls:
            self.assertTrue(debut.startswith("data:font/woff2;base64,"))

    def test_polices_integrees_identiques_aux_fichiers(self):
        attendu = {
            "JetBrains Mono": ("JetBrainsMono-latin.woff2", "400 800"),
            "Space Grotesk": ("SpaceGrotesk-latin.woff2", "400 700"),
        }
        blocs = re.findall(r"@font-face \{(.*?)\}", style.CSS)
        self.assertEqual(len(blocs), 2)
        for bloc in blocs:
            famille = re.search(r"font-family: '([^']+)'", bloc).group(1)
            fichier, graisses = attendu[famille]
            with self.subTest(police=famille):
                self.assertIn(f"font-weight: {graisses};", bloc)
                self.assertIn("font-display: swap;", bloc)
                donnees = re.search(r"base64,([A-Za-z0-9+/=]+)", bloc).group(1)
                octets = base64.b64decode(donnees)
                self.assertEqual(octets, (RACINE / "static" / fichier).read_bytes())
                self.assertEqual(octets[:4], b"wOF2")

    def test_licences_presentes(self):
        texte = (RACINE / "static" / "LICENSES.txt").read_text(encoding="utf-8")
        self.assertFalse("Open Font License" not in texte, "licence OFL absente")
        self.assertFalse("JetBrains Mono" not in texte, "JetBrains Mono absente")
        self.assertFalse("Space Grotesk" not in texte, "Space Grotesk absente")

    def test_sources_sans_markdown_html_ni_police_google(self):
        source_app = (RACINE / "app.py").read_text(encoding="utf-8")
        source_style = (RACINE / "style.py").read_text(encoding="utf-8")
        for interdit in ("gr." + "Markdown", "gr." + "HTML", "Google" + "Font"):
            self.assertFalse(interdit in source_app, f"app.py : {interdit}")
        self.assertFalse(("Google" + "Font") in source_style, "style.py : police Google")
        self.assertFalse(("gr." + "Markdown") in source_style, "style.py : Markdown")


def regles_css(css):
    """Liste (selecteur, declarations) ; commentaires retires, blocs @media aplatis."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"@media[^{]*\{", "", css)
    regles = []
    for selecteurs, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for selecteur in selecteurs.split(","):
            regles.append((" ".join(selecteur.split()), declarations))
    return regles


COULEUR_IMPORTANTE = re.compile(r"(?<![-\w])color:\s*(#[0-9A-Fa-f]{6})\s*!important")


class TestCouleursEtLargeurs(unittest.TestCase):
    def setUp(self):
        self.regles = regles_css(style.CSS_REGLES)

    def couleurs(self, classe):
        """Couleurs !important des regles prefixees par .bobot-bloc qui visent cette classe."""
        trouvees = []
        for selecteur, declarations in self.regles:
            dernier = selecteur.split(" ")[-1]
            if selecteur.startswith(".bobot-bloc ") and classe in dernier.split(":")[0]:
                trouvees += COULEUR_IMPORTANTE.findall(declarations)
        return trouvees

    def test_couleurs_explicites_sur_fond_bleu_nuit(self):
        attendues = {
            ".bobot-logo-mot": "#FFFFFF",
            ".bobot-run": "#FFFFFF",
            ".bobot-entete-libelle": "#FFFFFF",
            ".bobot-bandeau": "#FFFFFF",
            ".bobot-pied-avert": "#FFDFA6",
            ".bobot-pied-droits": "#C9DAE3",
        }
        for classe, couleur in attendues.items():
            with self.subTest(classe=classe):
                self.assertEqual(self.couleurs(classe), [couleur])

    def test_mot_du_logotype_dans_l_entete_et_le_pied(self):
        self.assertIn('class="bobot-logo-mot">bobot</span>', style.LOGO_HTML)
        self.assertIn(style.LOGO_HTML, style.ENTETE_HTML)
        self.assertIn(style.LOGO_HTML, style.PIED_HTML)

    def test_aucune_largeur_fixe_superieure_a_1100px(self):
        largeurs = re.findall(r"(?<![-\w])(?:max-|min-)?width:\s*(\d+(?:\.\d+)?)px", style.CSS_REGLES)
        self.assertTrue(largeurs)
        for largeur in largeurs:
            self.assertLessEqual(float(largeur), 1100)

    def test_conteneur_sur_toute_la_largeur_sans_defilement_horizontal(self):
        conteneur = [d for s, d in self.regles if s == ".gradio-container" and "width" in d]
        self.assertTrue(conteneur)
        for declarations in conteneur:
            self.assertIn("max-width: 100% !important", declarations)
            self.assertIsNone(re.search(r"(?<![-\w])width:\s*\d+px", declarations))
        corps = [d for s, d in self.regles if s in ("html", "body") and "overflow-x" in d]
        self.assertTrue(any("overflow-x: hidden" in d for d in corps))

    def test_bandes_sur_toute_la_largeur(self):
        for classe in (".bobot-entete", ".bobot-hero", ".bobot-pied"):
            with self.subTest(bande=classe):
                regles = [d for s, d in self.regles if s == ".bobot-bloc " + classe]
                self.assertTrue(regles)
                self.assertTrue(any("width: 100%" in d for d in regles))

    def test_cartes_jamais_plus_larges_que_la_page(self):
        cartes = [d for s, d in self.regles if s == ".bobot-carte"]
        self.assertTrue(cartes)
        principale = cartes[0]
        for attendu in ("box-sizing: border-box", "max-width:", "min-width: 0"):
            self.assertIn(attendu, principale)
        retraits = [int(n) for d in cartes for n in re.findall(r"width: calc\(100% - (\d+)px\)", d)]
        self.assertTrue(retraits)
        for retrait in retraits:
            # marge de chaque cote (retrait / 2) au moins egale a l'ombre de 7 px
            self.assertGreaterEqual(retrait / 2, 7)


class TestTheme(unittest.TestCase):
    def test_polices_en_chaines_sans_feuille_externe(self):
        self.assertEqual(style.THEME._stylesheets, [])
        self.assertIn("Space Grotesk", style.THEME.font)
        self.assertIn("JetBrains Mono", style.THEME.font_mono)

    def test_mode_sombre_identique_au_mode_clair(self):
        css = style.THEME._get_theme_css()
        clair = dict(re.findall(r"--([\w-]+):\s*([^;]*);", css.split(".dark, :root .dark")[0]))
        blocs = re.findall(r"\.dark, :root \.dark \{(.*?)\}", css, re.S)
        self.assertEqual(len(blocs), 1)
        sombre = dict(re.findall(r"--([\w-]+):\s*([^;]*);", blocs[0]))
        differences = [k for k, v in sombre.items() if "-" in k and clair.get(k) != v]
        self.assertEqual(differences, [])
        self.assertEqual(clair.get("body-background-fill"), "#FFFFFF")


class TestInterface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = app.creer_interface()

    def test_construite_sans_serveur(self):
        self.assertIsInstance(self.demo, gr.Blocks)
        self.assertFalse(getattr(self.demo, "is_running", False))
        self.assertIsNone(getattr(self.demo, "server", None))

    def test_reponse_en_texte_brut_non_interactive(self):
        reponse = composant(self.demo, "bobot-reponse")
        self.assertIs(type(reponse), gr.Textbox)
        self.assertFalse(reponse.interactive)
        self.assertEqual(reponse.type, "text")
        self.assertFalse(reponse.buttons)

    def test_champ_question(self):
        question = composant(self.demo, "bobot-question")
        self.assertIs(type(question), gr.Textbox)
        self.assertEqual(question.max_length, 1000)
        self.assertEqual(question.lines, 2)

    def test_aucun_markdown_et_html_uniquement_statique(self):
        for bloc in self.demo.blocks.values():
            self.assertNotIsInstance(bloc, gr.Markdown)
            if isinstance(bloc, gr.HTML):
                self.assertIn(bloc.value, style.BLOCS_HTML)
                self.assertIsNone(bloc.js_on_load)
                self.assertIn("bobot-bloc", bloc.elem_classes)

    def test_la_question_va_seulement_vers_la_zone_de_reponse(self):
        config = self.demo.get_config_file()
        question = composant(self.demo, "bobot-question")
        reponse = composant(self.demo, "bobot-reponse")
        vers_reponse = [d for d in config["dependencies"] if reponse._id in d.get("outputs", [])]
        self.assertEqual(len(vers_reponse), 1)
        self.assertEqual(list(vers_reponse[0]["inputs"]), [question._id])
        self.assertEqual(list(vers_reponse[0]["outputs"]), [reponse._id])
        ids_html = {b._id for b in self.demo.blocks.values() if isinstance(b, gr.HTML)}
        for dependance in config["dependencies"]:
            self.assertFalse(ids_html & set(dependance.get("outputs", [])))

    def test_options_de_lancement(self):
        options = app.options_lancement()
        self.assertEqual(options["footer_links"], [])
        self.assertIs(options["mcp_server"], False)
        self.assertIs(options["theme"], style.THEME)
        self.assertIs(options["css"], style.CSS)
        self.assertEqual(options["server_port"], 7860)

    def test_config_sans_url_externe_de_police_ou_de_script(self):
        demo = app.creer_interface()
        config = config_comme_au_lancement(demo)
        texte = sans_polices(
            json.dumps(config, default=str) + demo.theme_css + json.dumps(demo.stylesheets)
        ).lower()
        for interdit in ("googleapis", "gstatic", "cdn"):
            self.assertFalse(interdit in texte, f"configuration : {interdit!r}")
        self.assertEqual(demo.stylesheets, [])


class TestCarteAdminEtPied(unittest.TestCase):
    """Bloc 11 : carte d'administration et phrase des journaux, tout en texte statique."""

    def test_textes_statiques(self):
        self.assertEqual(style.BANDEAU_ADMIN_HTML, '<div class="bobot-bandeau">03 / Administration</div>')
        self.assertIn(style.BANDEAU_ADMIN_HTML, style.BLOCS_HTML)
        self.assertIn(style.PIED_JOURNAL_HTML, style.BLOCS_HTML)
        self.assertEqual(style.PHRASE_JOURNAL, "Les questions sont enregistrées pendant 30 jours.")
        self.assertIn(style.PHRASE_JOURNAL, style.PIED_JOURNAL_HTML)
        self.assertNotIn(style.PHRASE_JOURNAL, style.PIED_HTML)
        for html in (style.BANDEAU_ADMIN_HTML, style.PIED_JOURNAL_HTML):
            self.assertNotIn("<a", html.lower())
            self.assertNotIn("{", html)

    def test_couleur_de_la_phrase_des_journaux(self):
        regles = regles_css(style.CSS_REGLES)
        couleurs = [c for s, d in regles if s == ".bobot-bloc .bobot-pied .bobot-pied-journal"
                    for c in COULEUR_IMPORTANTE.findall(d)]
        self.assertEqual(couleurs, ["#C9DAE3"])

    def test_pied_selon_les_journaux(self):
        for actif, attendu, absent in ((False, style.PIED_HTML, style.PIED_JOURNAL_HTML),
                                       (True, style.PIED_JOURNAL_HTML, style.PIED_HTML)):
            with self.subTest(journal_actif=actif):
                demo = app.creer_interface(journal_actif=actif)
                valeurs = [b.value for b in demo.blocks.values() if isinstance(b, gr.HTML)]
                self.assertIn(attendu, valeurs)
                self.assertNotIn(absent, valeurs)

    def test_interface_avec_connexion_html_uniquement_statique(self):
        demo = app.creer_interface(connexion_active=True, journal_actif=True)
        valeurs = []
        for bloc in demo.blocks.values():
            self.assertNotIsInstance(bloc, gr.Markdown)
            if isinstance(bloc, gr.HTML):
                self.assertIn(bloc.value, style.BLOCS_HTML)
                self.assertIsNone(bloc.js_on_load)
                valeurs.append(bloc.value)
        self.assertIn(style.BANDEAU_ADMIN_HTML, valeurs)
        config = demo.get_config_file()
        ids_html = {b._id for b in demo.blocks.values() if isinstance(b, gr.HTML)}
        for dependance in config["dependencies"]:
            self.assertFalse(ids_html & set(dependance.get("outputs", [])))
        self.assertNotIn("share", app.options_lancement())

    def test_app_sans_markdown_ni_html_ni_share(self):
        source = (RACINE / "app.py").read_text(encoding="utf-8")
        for interdit in ("gr." + "Markdown", "gr." + "HTML", "share" + "=True", "share" + "=", 'api_visibility="public"'):
            self.assertFalse(interdit in source, f"app.py : {interdit}")


BALISE_A = re.compile(r"<a\b[^>]*>", re.IGNORECASE)
LIEN_ATTENDU = '<a class="bobot-deconnexion" href="logout">'


class TestDeconnexionEtExemples(unittest.TestCase):
    """Bloc 13 : lien « Se deconnecter » (seul lien permis) et espace sous les exemples."""

    def test_un_seul_lien_dans_toute_l_interface(self):
        # Ancienne attente : aucun lien dans les blocs HTML (verifie seulement pour la
        # carte admin et le pied). Nouvelle : exactement UN lien, ce lien-la, et
        # uniquement dans l'en-tete avec connexion.
        liens = [(i, b) for i, html in enumerate(style.BLOCS_HTML) for b in BALISE_A.findall(html)]
        self.assertEqual(liens, [(style.BLOCS_HTML.index(style.ENTETE_CONNEXION_HTML), LIEN_ATTENDU)])
        self.assertEqual(style.ENTETE_CONNEXION_HTML.lower().count("<a"), 1)
        self.assertNotIn("<a", style.ENTETE_HTML.lower())
        self.assertIn(LIEN_ATTENDU + "Se déconnecter</a>", style.ENTETE_CONNEXION_HTML)

    def test_lien_relatif_interne_sans_script(self):
        self.assertEqual(style.ROUTE_DECONNEXION, "logout")
        lien = style.LIEN_DECONNEXION_HTML
        for interdit in ("://", "//", "javascript", "target=", "<script", "http"):
            self.assertNotIn(interdit, lien.lower())
        self.assertIsNone(ATTRIBUT_ON.search(lien))
        self.assertFalse(style.ROUTE_DECONNEXION.startswith("/"))
        self.assertNotIn(":", style.ROUTE_DECONNEXION)

    def test_entete_selon_la_connexion(self):
        for active, attendu, absent in ((False, style.ENTETE_HTML, style.ENTETE_CONNEXION_HTML),
                                        (True, style.ENTETE_CONNEXION_HTML, style.ENTETE_HTML)):
            with self.subTest(connexion_active=active):
                demo = app.creer_interface(connexion_active=active)
                valeurs = [b.value for b in demo.blocks.values() if isinstance(b, gr.HTML)]
                self.assertIn(attendu, valeurs)
                self.assertNotIn(absent, valeurs)
                self.assertEqual(sum("bobot-deconnexion" in v for v in valeurs), int(active))

    def test_couleurs_du_lien_sur_fond_bleu_nuit(self):
        regles = regles_css(style.CSS_REGLES)
        couleurs = [c for s, d in regles if s.startswith(".bobot-bloc .bobot-entete a.bobot-deconnexion")
                    for c in COULEUR_IMPORTANTE.findall(d)]
        self.assertEqual(couleurs, ["#FFDFA6", "#FFFFFF"])  # normal, puis survol

    def test_espace_sous_les_exemples(self):
        regles = dict(regles_css(style.CSS_REGLES))
        ombre = re.search(r"box-shadow:\s*(\d+)px\s+(\d+)px", regles["#bobot-exemples button"])
        decalage_vertical = int(ombre.group(2))
        survol = re.search(r"translate\(\d+px,\s*(\d+)px\)", regles["#bobot-exemples button:hover"])
        deplacement_survol = int(survol.group(1))
        rangee = regles["#bobot-exemples .gallery"]
        self.assertIn("overflow: visible !important", rangee)
        padding = re.search(r"padding:\s*(\d+)(?:px)?\s+(\d+)(?:px)?\s+(\d+)px\s+(\d+)(?:px)?", rangee)
        bas, droite = int(padding.group(3)), int(padding.group(2))
        # au moins la hauteur de l'ombre (et le decalage au survol), plus une marge de 8 px
        self.assertGreaterEqual(bas, decalage_vertical + deplacement_survol + 8)
        self.assertGreaterEqual(droite, int(ombre.group(1)) + 2)
        bloc = regles["#bobot-exemples"]
        self.assertIn("overflow: visible !important", bloc)
        self.assertIn("max-width: 100% !important", bloc)


if __name__ == "__main__":
    unittest.main()
