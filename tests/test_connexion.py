"""Tests de la connexion, des roles et de la carte d'administration.

Mots de passe factices crees par les tests ; aucun reseau (TestClient de
FastAPI appelle l'application Gradio en memoire, sans serveur ni port).
"""

import hmac
import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

import gradio as gr
from fastapi.testclient import TestClient
from gradio.helpers import special_args

import app
from agent import JournalJsonl, horodatage_utc

MDP_PROF = "mot-de-passe-prof-factice"  # 25 caracteres
MDP_ADMIN = "mot-de-passe-admin-factice"  # 26 caracteres
ENV_CONNEXION = {"BOBOTRUN_USER_PASSWORD": MDP_PROF, "BOBOTRUN_ADMIN_PASSWORD": MDP_ADMIN}
DEBUT = 1_800_000_000.0


def requete(nom):
    return gr.Request(username=nom)


def composant(demo, elem_id):
    for bloc in demo.blocks.values():
        if getattr(bloc, "elem_id", None) == elem_id:
            return bloc
    return None


class TestConfiguration(unittest.TestCase):
    def test_aucune_variable_pas_de_connexion(self):
        configuration = app.lire_configuration({})
        self.assertFalse(configuration.connexion_active)
        self.assertIsNone(configuration.mots_de_passe)
        self.assertEqual(configuration.limite, 15)
        self.assertIsNone(configuration.dossier_donnees)

    def test_deux_variables_valides(self):
        configuration = app.lire_configuration(ENV_CONNEXION)
        self.assertTrue(configuration.connexion_active)
        self.assertEqual(configuration.mots_de_passe, {"prof": MDP_PROF, "admin": MDP_ADMIN})
        self.assertNotIn(MDP_PROF, repr(configuration))
        self.assertNotIn(MDP_ADMIN, repr(configuration))

    def test_une_seule_variable_refusee_sans_afficher_la_valeur(self):
        for env in ({"BOBOTRUN_USER_PASSWORD": MDP_PROF}, {"BOBOTRUN_ADMIN_PASSWORD": MDP_ADMIN}):
            with self.subTest(variables=list(env)):
                with self.assertRaises(app.ErreurConfiguration) as contexte:
                    app.lire_configuration(env)
                message = str(contexte.exception)
                self.assertIn("toutes les deux", message)
                for valeur in env.values():
                    self.assertNotIn(valeur, message)

    def test_mot_de_passe_trop_court(self):
        court = "a" * 15
        for variable in ("BOBOTRUN_USER_PASSWORD", "BOBOTRUN_ADMIN_PASSWORD"):
            with self.subTest(variable=variable):
                env = dict(ENV_CONNEXION, **{variable: court})
                with self.assertRaises(app.ErreurConfiguration) as contexte:
                    app.lire_configuration(env)
                self.assertIn(variable, str(contexte.exception))
                self.assertIn("16", str(contexte.exception))
                self.assertNotIn(court, str(contexte.exception))
        vide = dict(ENV_CONNEXION, BOBOTRUN_USER_PASSWORD="")
        with self.assertRaises(app.ErreurConfiguration):
            app.lire_configuration(vide)

    def test_16_caracteres_acceptes(self):
        env = {"BOBOTRUN_USER_PASSWORD": "p" * 16, "BOBOTRUN_ADMIN_PASSWORD": "a" * 16}
        self.assertTrue(app.lire_configuration(env).connexion_active)

    def test_main_refuse_de_demarrer_sans_afficher_de_valeur(self):
        sortie = io.StringIO()
        with redirect_stderr(sortie), mock.patch.object(gr.Blocks, "launch") as launch:
            code = app.main({"BOBOTRUN_USER_PASSWORD": MDP_PROF})
        self.assertEqual(code, 2)
        launch.assert_not_called()
        self.assertIn("démarrage refusé", sortie.getvalue())
        self.assertNotIn(MDP_PROF, sortie.getvalue())

    def test_main_lance_avec_auth_si_connexion(self):
        ancien = app.ETAT
        try:
            with mock.patch.object(gr.Blocks, "launch") as launch:
                self.assertEqual(app.main(ENV_CONNEXION), 0)
            options = launch.call_args.kwargs
            self.assertTrue(callable(options["auth"]))
            self.assertTrue(options["auth"]("prof", MDP_PROF))
            self.assertNotIn("share", options)
            with mock.patch.object(gr.Blocks, "launch") as launch:
                self.assertEqual(app.main({}), 0)
            self.assertNotIn("auth", launch.call_args.kwargs)
        finally:
            app.ETAT = ancien


class TestVerification(unittest.TestCase):
    def setUp(self):
        self.verifier = app.creer_verification({"prof": MDP_PROF, "admin": MDP_ADMIN})

    def test_bons_identifiants_acceptes(self):
        self.assertIs(self.verifier("prof", MDP_PROF), True)
        self.assertIs(self.verifier("admin", MDP_ADMIN), True)

    def test_mauvais_identifiants_refuses(self):
        for utilisateur, mot_de_passe in (
            ("prof", "mauvais-mot-de-passe-123"),
            ("prof", MDP_ADMIN),
            ("admin", MDP_PROF),
            ("inconnu", MDP_PROF),
            ("Prof", MDP_PROF),
            ("", ""),
            ("prof", MDP_PROF + " "),
            (None, None),
        ):
            with self.subTest(utilisateur=utilisateur):
                self.assertIs(self.verifier(utilisateur, mot_de_passe), False)

    def test_compare_digest_utilise_quatre_fois_a_chaque_essai(self):
        with mock.patch("app.hmac.compare_digest", wraps=hmac.compare_digest) as comparer:
            for utilisateur, mot_de_passe in (("prof", MDP_PROF), ("admin", "x"), ("zz", "y")):
                comparer.reset_mock()
                self.verifier(utilisateur, mot_de_passe)
                self.assertEqual(comparer.call_count, 4)

    def test_mot_de_passe_saisi_jamais_affiche(self):
        sortie = io.StringIO()
        with redirect_stderr(sortie), mock.patch("sys.stdout", new=io.StringIO()) as stdout:
            self.verifier("prof", "saisie-a-ne-jamais-afficher")
        self.assertEqual(sortie.getvalue(), "")
        self.assertEqual(stdout.getvalue(), "")


class TestConnexionGradio(unittest.TestCase):
    """La vraie route /login de Gradio 6.34, appelee en memoire."""

    @classmethod
    def setUpClass(cls):
        demo = app.creer_interface(connexion_active=True)
        demo.auth = app.creer_verification({"prof": MDP_PROF, "admin": MDP_ADMIN})
        demo.auth_message = None
        cls.client = TestClient(gr.routes.App.create_app(demo))

    def test_page_protegee_sans_connexion(self):
        client = TestClient(self.client.app)
        self.assertEqual(client.get("/config").status_code, 401)

    def test_mauvais_mot_de_passe(self):
        client = TestClient(self.client.app)
        reponse = client.post("/login", data={"username": "prof", "password": MDP_ADMIN})
        self.assertEqual(reponse.status_code, 400)
        self.assertEqual(client.get("/config").status_code, 401)

    def test_bon_mot_de_passe_et_nom_d_utilisateur(self):
        client = TestClient(self.client.app)
        reponse = client.post("/login", data={"username": "admin", "password": MDP_ADMIN})
        self.assertEqual(reponse.status_code, 200)
        config = client.get("/config")
        self.assertEqual(config.status_code, 200)
        self.assertEqual(config.json()["username"], "admin")


class TestRole(unittest.TestCase):
    def test_roles(self):
        self.assertEqual(app.role(requete("admin")), "admin")
        self.assertEqual(app.role(requete("prof")), "user")
        for nom in (None, "", "Admin", "autre"):
            with self.subTest(nom=nom):
                self.assertIsNone(app.role(requete(nom)))
        self.assertIsNone(app.role(None))

    def test_gradio_injecte_la_requete(self):
        req = requete("admin")
        for fonction, entrees in ((app.contenu_admin, []), (app.au_chargement, []), (app.interroger, ["q"])):
            with self.subTest(fonction=fonction.__name__):
                resultat = special_args(fonction, inputs=list(entrees), request=req)[0]
                self.assertIs(resultat[-1], req)


class TestCarteAdmin(unittest.TestCase):
    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        dossier = Path(self._dossier.name)
        horloge = lambda: DEBUT  # noqa: E731
        trace = JournalJsonl(dossier / "trace.jsonl", horloge)
        trace.ajouter({
            "horodatage": horodatage_utc(DEBUT), "question": "Combien font 2+2 ?",
            "etapes": [{"outil": "calculatrice", "arguments": '{"expression": "2+2"}'},
                       {"outil": "calculatrice", "resultat": "4"}],
            "reponse": "4", "duree_ms": 12, "erreur": None,
        })
        configuration = app.Configuration(
            mots_de_passe={"prof": MDP_PROF, "admin": MDP_ADMIN}, limite=15,
            dossier_donnees=str(dossier),
        )
        self.etat = app.construire_etat(configuration, horloge)
        self.etat.journal_usage.ajouter({
            "horodatage": horodatage_utc(DEBUT), "utilisateur": "prof",
            "question": "Combien font 2+2 ?", "duree_ms": 15, "statut": "ok",
        })
        self.patch = mock.patch.object(app, "ETAT", self.etat)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self._dossier.cleanup()

    def test_prof_obtient_du_vide(self):
        self.assertEqual(app.contenu_admin(requete("prof")), ("", ""))
        colonne, parcours, usage = app.au_chargement(requete("prof"))
        self.assertFalse(colonne.visible)
        self.assertEqual((parcours, usage), ("", ""))

    def test_sans_role_obtient_du_vide(self):
        self.assertEqual(app.contenu_admin(None), ("", ""))
        self.assertEqual(app.contenu_admin(requete(None)), ("", ""))
        self.assertEqual(app.contenu_admin(requete("inconnu")), ("", ""))

    def test_admin_obtient_le_contenu(self):
        parcours, usage = app.contenu_admin(requete("admin"))
        self.assertIn("Question : Combien font 2+2 ?", parcours)
        self.assertIn('→ calculatrice {"expression": "2+2"}', parcours)
        self.assertIn("← calculatrice : 4", parcours)
        self.assertIn("Réponse : 4", parcours)
        self.assertTrue(usage.startswith("prof : 0 utilisées / 15 sur les dernières 24 h"))
        self.assertIn("prof · ok · 15 ms · Combien font 2+2 ?", usage)
        colonne, parcours2, _ = app.au_chargement(requete("admin"))
        self.assertTrue(colonne.visible)
        self.assertEqual(parcours2, parcours)

    def test_config_envoyee_au_navigateur_carte_masquee_et_vide(self):
        demo = app.creer_interface(connexion_active=True, journal_actif=True)
        config = demo.get_config_file()
        props = {c["id"]: c.get("props", {}) for c in config["components"]}
        carte = composant(demo, "bobot-admin")
        self.assertIs(type(carte), gr.Column)
        self.assertFalse(props[carte._id]["visible"])
        for elem_id in ("bobot-admin-parcours", "bobot-admin-usage"):
            with self.subTest(zone=elem_id):
                zone = composant(demo, elem_id)
                self.assertIs(type(zone), gr.Textbox)
                self.assertFalse(zone.interactive)
                self.assertEqual(zone.type, "text")
                self.assertEqual(props[zone._id].get("value"), "")
        bouton = composant(demo, "bobot-admin-actualiser")
        self.assertEqual(bouton.value, "Actualiser")
        for dependance in config["dependencies"]:
            self.assertEqual(dependance["api_visibility"], "private")

    def test_sans_connexion_aucune_carte_admin(self):
        demo = app.creer_interface()
        for elem_id in ("bobot-admin", "bobot-admin-parcours", "bobot-admin-usage", "bobot-admin-actualiser"):
            self.assertIsNone(composant(demo, elem_id))
        sans = len(demo.get_config_file()["dependencies"])
        avec = len(app.creer_interface(connexion_active=True).get_config_file()["dependencies"])
        self.assertEqual(avec, sans + 2)  # Actualiser + chargement, seulement avec connexion


if __name__ == "__main__":
    unittest.main()
