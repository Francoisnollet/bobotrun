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


if __name__ == "__main__":
    unittest.main()
