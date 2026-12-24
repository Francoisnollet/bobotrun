"""Vrai lancement de l'interface (demo.launch), avec et sans connexion.

Le test qui remplace launch par un faux (test_connexion) n'aurait jamais vu
l'erreur « When localhost is not accessible... » : ici, Gradio demarre
vraiment un serveur sur 127.0.0.1, sur un port libre, sans bloquer le test,
et fait sa propre verification (une requete HEAD sur l'adresse locale).
Le serveur est toujours arrete a la fin, meme en cas d'echec.

Aucun appel externe : mots de passe factices, statistiques de Gradio
coupees par app.py, pas de lien public (GRADIO_SHARE retire pendant le
test). Les variables de proxy de la fenetre ne sont PAS retirees : si l'une
d'elles detourne les requetes vers 127.0.0.1, ce test echoue comme le vrai
demarrage, et le message d'echec donne leurs noms (jamais leurs valeurs).
"""

import os
import re
import socket
import threading
import time
import unittest
from unittest import mock

import httpx

import app

MDP_PROF = "mot-de-passe-prof-factice"  # 25 caracteres
MDP_ADMIN = "mot-de-passe-admin-factice"  # 26 caracteres
ENV_CONNEXION = {"BOBOTRUN_USER_PASSWORD": MDP_PROF, "BOBOTRUN_ADMIN_PASSWORD": MDP_ADMIN}
DELAI_MAX_LANCEMENT = 60  # secondes
STATUTS_ACCEPTES_PAR_GRADIO = (200, 401, 301, 302, 303, 307, 308)  # networking.url_ok
# Le lien lui-meme (pas le nom de classe, qui figure aussi dans le CSS envoye avec
# chaque page) ; dans la page, le HTML est dans une chaine JSON (guillemets et
# accents eventuellement echappes).
LIEN_HREF = re.compile(r'href=\\*"logout\\*"')
LIEN_TEXTE = re.compile(r"Se d(?:é|\\u00e9)connecter")


def port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def port_ouvert(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def noms_des_variables_de_proxy():
    """Noms seulement : la valeur d'une variable n'est jamais lue ni affichee."""
    return sorted(nom for nom in os.environ if "proxy" in nom.lower())


class TestVraiLancement(unittest.TestCase):
    def lancer(self, environ):
        """Lance l'interface comme main(), puis renvoie (demo, port, erreur)."""
        etat = app.construire_etat(app.lire_configuration(environ))
        demo = app.creer_interface(connexion_active=etat.connexion_active, journal_actif=False)
        options = app.options_lancement(etat)
        options["server_name"] = "127.0.0.1"
        options["server_port"] = port_libre()
        self.assertNotIn("share", options)
        erreurs = []

        def lancement():
            try:
                demo.launch(prevent_thread_lock=True, quiet=True, **options)
            except BaseException as erreur:  # rapportee au test, jamais avalee
                erreurs.append(erreur)

        fil = threading.Thread(target=lancement, daemon=True)
        self.addCleanup(self.arreter, demo, options["server_port"])
        fil.start()
        fil.join(DELAI_MAX_LANCEMENT)
        if fil.is_alive():
            self.fail(f"launch n'a pas rendu la main en {DELAI_MAX_LANCEMENT} s")
        return demo, options["server_port"], (erreurs[0] if erreurs else None)

    def arreter(self, demo, port):
        demo.close()
        limite = time.monotonic() + 10
        while port_ouvert(port) and time.monotonic() < limite:
            time.sleep(0.1)
        self.assertFalse(port_ouvert(port), "le serveur est reste ouvert apres close()")

    def verifier_demarrage(self, demo, port, erreur):
        if erreur is not None:
            self.fail(
                f"launch a leve {type(erreur).__name__} : {erreur} "
                f"(variables de proxy presentes : {noms_des_variables_de_proxy() or 'aucune'})"
            )
        self.assertIs(demo.share, False)
        self.assertIs(demo.analytics_enabled, False)
        self.assertEqual(demo.local_url, f"http://127.0.0.1:{port}/")
        # La meme requete que la verification de Gradio, refaite pour le rapport.
        reponse = httpx.head(demo.local_url, timeout=5, verify=False)
        self.assertIn(reponse.status_code, STATUTS_ACCEPTES_PAR_GRADIO)
        return reponse.status_code

    def test_vrai_lancement_avec_connexion(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("GRADIO_SHARE", None)
            demo, port, erreur = self.lancer(ENV_CONNEXION)
            self.verifier_demarrage(demo, port, erreur)
            base = f"http://127.0.0.1:{port}"
            with httpx.Client(base_url=base, timeout=5) as client:
                self.assertEqual(client.get("/config").status_code, 401)
                self.assertEqual(
                    client.post("/login", data={"username": "prof", "password": "faux"}).status_code,
                    400,
                )
                connexion = client.post("/login", data={"username": "prof", "password": MDP_PROF})
                self.assertEqual(connexion.status_code, 200)
                config = client.get("/config")
                self.assertEqual(config.status_code, 200)
                self.assertEqual(config.json()["username"], "prof")

    def test_deconnexion(self):
        """Bloc 13 : la route /logout de Gradio ferme vraiment la session."""
        with mock.patch.dict(os.environ):
            os.environ.pop("GRADIO_SHARE", None)
            demo, port, erreur = self.lancer(ENV_CONNEXION)
            self.verifier_demarrage(demo, port, erreur)
            base = f"http://127.0.0.1:{port}"
            with httpx.Client(base_url=base, timeout=5) as client, \
                    httpx.Client(base_url=base, timeout=5) as autre_session:
                for session in (client, autre_session):
                    reponse = session.post("/login", data={"username": "prof", "password": MDP_PROF})
                    self.assertEqual(reponse.status_code, 200)
                noms = [n for n in client.cookies.keys() if n.startswith("access-token-unsecure-")]
                self.assertEqual(len(noms), 1)
                ancien_jeton = client.cookies[noms[0]]
                cookie_id = noms[0][len("access-token-unsecure-"):]

                page = client.get("/")
                self.assertRegex(page.text, LIEN_HREF)  # le lien est dans la page
                self.assertRegex(page.text, LIEN_TEXTE)
                self.assertNotIn("auth_required", page.text)

                sortie = client.get("/logout", follow_redirects=False)
                self.assertEqual(sortie.status_code, 302)
                self.assertEqual(sortie.headers["location"].rstrip("/"), base)
                effaces = [h.split("=", 1)[0] for h in sortie.headers.get_list("set-cookie")
                           if "max-age=0" in h.lower()]
                self.assertIn(f"access-token-{cookie_id}", effaces)
                self.assertIn(f"access-token-unsecure-{cookie_id}", effaces)

                # Retour a l'ecran de connexion : page principale et /config.
                self.assertEqual(client.get("/config").status_code, 401)
                self.assertIn("auth_required", client.get("/").text)
                # Autre session du meme compte : fermee aussi (Gradio retire TOUS les
                # jetons de cet utilisateur, comportement par defaut de /logout).
                self.assertEqual(autre_session.get("/config").status_code, 401)

            # L'ancien jeton, renvoye a la main, ne donne plus acces.
            cookies = {f"access-token-{cookie_id}": ancien_jeton,
                       f"access-token-unsecure-{cookie_id}": ancien_jeton}
            with httpx.Client(base_url=base, timeout=5, cookies=cookies) as rejoue:
                self.assertEqual(rejoue.get("/config").status_code, 401)
                self.assertIn("auth_required", rejoue.get("/").text)

    def test_vrai_lancement_sans_connexion(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("GRADIO_SHARE", None)
            demo, port, erreur = self.lancer({})
            self.verifier_demarrage(demo, port, erreur)
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
                config = client.get("/config")
                self.assertEqual(config.status_code, 200)
                self.assertIsNone(config.json().get("username"))
                # Bloc 13 : sans connexion, aucun lien de deconnexion dans la page.
                page = client.get("/")
                self.assertEqual(page.status_code, 200)
                self.assertIn("bobot-entete", page.text)
                self.assertIsNone(LIEN_HREF.search(page.text), "lien de deconnexion present")
                self.assertIsNone(LIEN_TEXTE.search(page.text), "texte du lien present")


if __name__ == "__main__":
    unittest.main()
