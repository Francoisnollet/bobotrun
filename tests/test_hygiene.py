"""Tests d'hygiene : pas de secrets, pas d'evaluation de code, pas de fins de ligne CRLF.

Regles de securite de ce fichier :
- les fichiers de secrets (fichier des cles, .pem, .key) ne sont JAMAIS ouverts :
  ils sont ecartes d'apres leur seul nom, avant toute lecture ;
- les messages d'echec ne recopient jamais le contenu d'un fichier
  (seulement le nom du fichier et ce qui est cherche).

Les chaines interdites sont assemblees par concatenation pour que ce fichier
ne se signale pas lui-meme.
"""

import re
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# design_ref : maquette externe en lecture seule (non livree, ignoree par git et docker).
# data : journaux locaux (questions des utilisateurs), ignores par git et docker.
DOSSIERS_EXCLUS = {".venv", ".claude", "__pycache__", ".gradio", ".git", "design_ref", "data"}
# Fichiers binaires (polices, images) : jamais lus comme du texte.
EXTENSIONS_BINAIRES = {".woff2", ".png"}
# CLAUDE.md appartient a l'utilisateur (fins de ligne CRLF) : on n'y touche pas.
FICHIERS_EXCLUS = {"CLAUDE.md"}

NOM_SECRETS = "." + "env"
EXTENSIONS_SECRETES = {".pem", ".key"}

NOM_FICHIER_SECRETS = re.compile(re.escape(NOM_SECRETS) + r"(?![A-Za-z0-9_])")
CHAINES_INTERDITES = [
    "dot" + "env",
    "gsk" + "_",
    "tvly" + "-",
    "ev" + "al(",
    "ex" + "ec(",
]


def est_fichier_secret(chemin):
    """Decide d'apres le NOM seulement (le fichier n'est pas ouvert)."""
    nom = chemin.name
    return (
        nom == NOM_SECRETS
        or nom.startswith(NOM_SECRETS + ".")
        or chemin.suffix.lower() in EXTENSIONS_SECRETES
    )


def fichiers_du_projet():
    for chemin in RACINE.rglob("*"):
        relatif = chemin.relative_to(RACINE)
        if any(partie in DOSSIERS_EXCLUS for partie in relatif.parts):
            continue
        if est_fichier_secret(chemin):
            continue
        if chemin.is_file() and chemin.name not in FICHIERS_EXCLUS and chemin.suffix != ".pyc":
            yield chemin


def fichiers_texte_du_projet():
    for chemin in fichiers_du_projet():
        if chemin.suffix.lower() not in EXTENSIONS_BINAIRES:
            yield chemin


class TestHygiene(unittest.TestCase):
    def test_fichiers_python_trouves(self):
        noms = {p.name for p in fichiers_du_projet() if p.suffix == ".py"}
        for attendu in ("agent.py", "server.py", "app.py", "start.py", "test_hygiene.py"):
            self.assertIn(attendu, noms)

    def test_fichiers_secrets_jamais_parcourus(self):
        for chemin in fichiers_du_projet():
            self.assertFalse(est_fichier_secret(chemin), chemin.name)
        self.assertTrue(est_fichier_secret(Path(NOM_SECRETS)))
        self.assertTrue(est_fichier_secret(Path(NOM_SECRETS + ".local")))
        self.assertTrue(est_fichier_secret(Path("cle.pem")))
        self.assertTrue(est_fichier_secret(Path("cle.key")))
        self.assertFalse(est_fichier_secret(Path(".venv")))

    def test_aucune_chaine_interdite_dans_les_py(self):
        for chemin in fichiers_du_projet():
            if chemin.suffix != ".py":
                continue
            texte = chemin.read_text(encoding="utf-8")
            nom = str(chemin.relative_to(RACINE))
            with self.subTest(fichier=nom):
                self.assertFalse(NOM_FICHIER_SECRETS.search(texte), f"{nom} : nom du fichier des secrets")
                for chaine in CHAINES_INTERDITES:
                    self.assertFalse(chaine in texte, f"{nom} : chaîne interdite {chaine!r}")

    def test_nom_du_fichier_des_secrets_seulement_dans_les_ignore(self):
        autorises = {".gitignore", ".dockerignore"}
        for chemin in fichiers_texte_du_projet():
            if chemin.suffix == ".py" or chemin.name in autorises:
                continue
            texte = chemin.read_text(encoding="utf-8")
            nom = str(chemin.relative_to(RACINE))
            with self.subTest(fichier=nom):
                self.assertFalse(NOM_FICHIER_SECRETS.search(texte), f"{nom} : nom du fichier des secrets")
                self.assertFalse(("dot" + "env") in texte, f"{nom} : paquet interdit")

    def test_aucune_fin_de_ligne_crlf(self):
        for chemin in fichiers_texte_du_projet():
            nom = str(chemin.relative_to(RACINE))
            with self.subTest(fichier=nom):
                self.assertFalse(b"\r\n" in chemin.read_bytes(), f"{nom} : fins de ligne CRLF")

    def test_binaires_jamais_lus_comme_du_texte(self):
        textes = {chemin.relative_to(RACINE).as_posix() for chemin in fichiers_texte_du_projet()}
        for nom in ("docs/interface.png", "static/JetBrainsMono-latin.woff2", "static/SpaceGrotesk-latin.woff2"):
            with self.subTest(fichier=nom):
                self.assertNotIn(nom, textes)

    def test_images_du_readme_presentes_dans_docs(self):
        # Seule l'existence du fichier est verifiee : l'image n'est jamais ouverte.
        texte = (RACINE / "README.md").read_text(encoding="utf-8")
        images = re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", texte)
        self.assertIn("docs/interface.png", images)
        for image in images:
            with self.subTest(image=image):
                self.assertTrue(image.startswith("docs/"), f"{image} : image hors de docs/")
                self.assertTrue((RACINE / image).is_file(), f"{image} : fichier absent")


if __name__ == "__main__":
    unittest.main()
