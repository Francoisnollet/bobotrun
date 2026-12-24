"""Tests statiques du Dockerfile, du .dockerignore, du .gitignore et du README.

Simple lecture de texte : aucun appel a docker. Les noms sensibles sont
assembles par concatenation pour que ce fichier ne se signale pas lui-meme.
"""

import json
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# Bloc 5 : ajout de style.py et des trois fichiers de static/ (avant : 5 fichiers).
FICHIERS_IMAGE = {
    "requirements.txt",
    "agent.py",
    "server.py",
    "app.py",
    "start.py",
    "style.py",
    "static/JetBrainsMono-latin.woff2",
    "static/SpaceGrotesk-latin.woff2",
    "static/LICENSES.txt",
}
SECRETS = "." + "env"


def lire(nom):
    return (RACINE / nom).read_text(encoding="utf-8")


def instructions_dockerfile():
    """Renvoie la liste (MOT_CLE, arguments), commentaires retires et lignes jointes."""
    lignes, courante = [], ""
    for ligne in lire("Dockerfile").splitlines():
        brute = ligne.strip()
        if not courante and (not brute or brute.startswith("#")):
            continue
        if brute.endswith("\\"):
            courante += brute[:-1] + " "
            continue
        lignes.append(courante + brute)
        courante = ""
    if courante:
        lignes.append(courante)
    resultat = []
    for ligne in lignes:
        mot, _, args = ligne.partition(" ")
        resultat.append((mot.upper(), args.strip()))
    return resultat


def lignes_utiles(nom):
    return [l.strip() for l in lire(nom).splitlines() if l.strip() and not l.strip().startswith("#")]


class TestDockerfile(unittest.TestCase):
    def setUp(self):
        self.instructions = instructions_dockerfile()
        self.mots = [mot for mot, _ in self.instructions]

    def arguments(self, mot):
        return [args for m, args in self.instructions if m == mot]

    def variables_env(self):
        valeurs = {}
        for args in self.arguments("ENV"):
            for paire in args.split():
                cle, _, valeur = paire.partition("=")
                valeurs[cle] = valeur
        return valeurs

    def test_image_de_base_python_311(self):
        self.assertEqual(self.instructions[0], ("FROM", "python:3.11-slim"))

    def test_utilisateur_non_administrateur(self):
        self.assertIn("USER", self.mots)
        utilisateur = self.arguments("USER")[-1]
        self.assertNotIn(utilisateur.split(":")[0], ("root", "0"))
        self.assertLess(self.mots.index("USER"), self.mots.index("CMD"))

    def test_aucun_copy_du_dossier_entier(self):
        self.assertNotIn("ADD", self.mots)
        for args in self.arguments("COPY"):
            morceaux = [m for m in args.split() if not m.startswith("--")]
            sources = morceaux[:-1]
            with self.subTest(copy=args):
                self.assertTrue(sources)
                for source in sources:
                    self.assertNotIn(source, (".", "./", "*"))
                    self.assertIn(source, FICHIERS_IMAGE)

    def test_tous_les_fichiers_necessaires_copies(self):
        copies = set()
        for args in self.arguments("COPY"):
            copies.update(m for m in args.split()[:-1] if not m.startswith("--"))
        self.assertEqual(copies, FICHIERS_IMAGE)

    def test_copie_un_fichier_par_ligne_au_meme_chemin(self):
        for args in self.arguments("COPY"):
            morceaux = [m for m in args.split() if not m.startswith("--")]
            with self.subTest(copy=args):
                self.assertEqual(len(morceaux), 2)
                self.assertEqual(morceaux[1], "/app/" + morceaux[0])

    def test_aucune_cle_dans_l_image(self):
        texte = lire("Dockerfile")
        for interdit in ("GROQ_API_KEY", "TAVILY_API_KEY", "gsk" + "_", "tvly" + "-", SECRETS):
            self.assertNotIn(interdit, texte)
        for cle in self.variables_env():
            for mot in ("KEY", "SECRET", "TOKEN", "PASSWORD"):
                self.assertNotIn(mot, cle.upper())
        self.assertNotIn("ARG", self.mots)

    def test_variables_d_environnement(self):
        attendues = {
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
            "BOBOTRUN_HOST": "0.0.0.0",
            "BOBOTRUN_UI_HOST": "0.0.0.0",
            "BOBOTRUN_API_URL": "http://127.0.0.1:8000",
            "GRADIO_ANALYTICS_ENABLED": "False",
        }
        self.assertEqual(self.variables_env(), attendues)

    def test_installation_sans_cache(self):
        self.assertIn("pip install --no-cache-dir -r requirements.txt", self.arguments("RUN"))
        self.assertLess(self.mots.index("COPY"), self.mots.index("RUN"))

    def test_workdir_et_ports(self):
        self.assertEqual(self.arguments("WORKDIR"), ["/app"])
        self.assertEqual(set(self.arguments("EXPOSE")[0].split()), {"8000", "7860"})

    def test_dossier_des_journaux_avant_user(self):
        # Bloc 11 : /app/data cree et confie a l'utilisateur non administrateur avant USER.
        commandes = [i for i, (m, a) in enumerate(self.instructions)
                     if m == "RUN" and "mkdir /app/data" in a]
        self.assertEqual(len(commandes), 1)
        args = self.instructions[commandes[0]][1]
        self.assertIn("chown bobotrun /app/data", args)
        self.assertIn("chmod 700 /app/data", args)
        self.assertLess(commandes[0], self.mots.index("USER"))

    def test_journaux_jamais_actives_dans_l_image(self):
        # Aucune instruction (commentaires exclus) ne definit ni n'utilise la variable.
        for mot, args in self.instructions:
            with self.subTest(instruction=mot):
                self.assertNotIn("BOBOTRUN_DATA_DIR", args)
        self.assertNotIn("BOBOTRUN_DATA_DIR", self.variables_env())
        for mot in ("BOBOTRUN_USER_PASSWORD", "BOBOTRUN_ADMIN_PASSWORD"):
            self.assertNotIn(mot, lire("Dockerfile"))
        self.assertNotIn("VOLUME", self.mots)

    def test_cmd_lance_start_py(self):
        self.assertEqual(self.mots[-1], "CMD")
        self.assertEqual(json.loads(self.arguments("CMD")[0]), ["python", "start.py"])


class TestEcouteParDefaut(unittest.TestCase):
    def test_127_par_defaut_dans_le_code(self):
        self.assertIn('os.environ.get("BOBOTRUN_HOST", "127.0.0.1")', lire("server.py"))
        self.assertIn('os.environ.get("BOBOTRUN_UI_HOST", "127.0.0.1")', lire("app.py"))
        self.assertIn('os.environ.get("BOBOTRUN_API_URL", "http://127.0.0.1:8000")', lire("app.py"))

    def test_0000_jamais_dans_le_code(self):
        for nom in ("agent.py", "server.py", "app.py", "start.py", "style.py"):
            with self.subTest(fichier=nom):
                self.assertNotIn("0.0.0.0", lire(nom))


class TestDockerignore(unittest.TestCase):
    def setUp(self):
        self.lignes = lignes_utiles(".dockerignore")

    def test_liste_blanche(self):
        self.assertEqual(self.lignes[0], "*")
        exceptions = {l[1:] for l in self.lignes if l.startswith("!")}
        self.assertEqual(exceptions, FICHIERS_IMAGE)

    def test_exclusions_explicites(self):
        # Bloc 11 : « data » ajoute (journaux locaux jamais copies dans l'image).
        for motif in (SECRETS, SECRETS + ".*", ".venv", ".git", ".claude", "CLAUDE.md", "design_ref", "data", "tests", "__pycache__"):
            with self.subTest(motif=motif):
                self.assertIn(motif, self.lignes)


class TestGitignore(unittest.TestCase):
    def test_motifs(self):
        lignes = lignes_utiles(".gitignore")
        # Bloc 11 : « data/ » ajoute (journaux).
        for motif in (".venv/", "__pycache__/", "*.pyc", SECRETS, SECRETS + ".*", ".claude/", "CLAUDE.md", "design_ref/", "data/"):
            with self.subTest(motif=motif):
                self.assertIn(motif, lignes)


class TestReadme(unittest.TestCase):
    def setUp(self):
        self.texte = lire("README.md")

    def test_commandes_docker(self):
        self.assertIn("docker build -t bobotrun .", self.texte)
        self.assertIn(
            "docker run --rm -e GROQ_API_KEY -e TAVILY_API_KEY "
            "-p 127.0.0.1:8000:8000 -p 127.0.0.1:7860:7860 bobotrun",
            self.texte,
        )

    def test_commande_des_tests(self):
        self.assertIn(r".venv\Scripts\python.exe -m unittest discover -s tests -v", self.texte)

    def test_section_acces_protege(self):
        self.assertIn("## Accès protégé et administration", self.texte)
        for variable in ("BOBOTRUN_USER_PASSWORD", "BOBOTRUN_ADMIN_PASSWORD",
                         "BOBOTRUN_USER_DAILY_LIMIT", "BOBOTRUN_DATA_DIR", "/app/data"):
            with self.subTest(variable=variable):
                self.assertIn(variable, self.texte)


if __name__ == "__main__":
    unittest.main()
