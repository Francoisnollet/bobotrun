"""Tests de la limite quotidienne (fenetre glissante de 24 h).

Horloge simulee (aucune attente) ; l'API est remplacee par un faux client qui
compte ses appels (aucun reseau).
"""

import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import gradio as gr

import app
from agent import JournalJsonl, horodatage_utc

JOUR = 24 * 3600
DEBUT = 1_800_000_000.0
MDP = {"prof": "mot-de-passe-prof-factice", "admin": "mot-de-passe-admin-factice"}


class FausseHorloge:
    def __init__(self, t=DEBUT):
        self.t = t
        self._verrou = threading.Lock()

    def __call__(self):
        with self._verrou:
            return self.t


class FauxClient:
    """Remplace requests.post : compte les appels, repond toujours « ok »."""

    def __init__(self):
        self.appels = 0
        self._verrou = threading.Lock()

    def __call__(self, *args, **kwargs):
        with self._verrou:
            self.appels += 1
        reponse = mock.Mock()
        reponse.json.return_value = {"output": "Réponse"}
        return reponse


PROF = gr.Request(username="prof")
ADMIN = gr.Request(username="admin")


class BaseQuota(unittest.TestCase):
    limite = 15

    def setUp(self):
        self.horloge = FausseHorloge()
        self.client = FauxClient()
        self.installer(app.Configuration(mots_de_passe=MDP, limite=self.limite))

    def installer(self, configuration, etat=None):
        self.etat = etat or app.construire_etat(configuration, self.horloge)
        for nom in ("patch_etat", "patch_post"):
            if hasattr(self, nom):
                getattr(self, nom).stop()
        self.patch_etat = mock.patch.object(app, "ETAT", self.etat)
        self.patch_post = mock.patch("app.requests.post", self.client)
        self.patch_etat.start()
        self.patch_post.start()

    def tearDown(self):
        self.patch_etat.stop()
        self.patch_post.stop()


class TestLimite(BaseQuota):
    def test_sous_la_limite(self):
        for i in range(14):
            texte = app.interroger(f"question {i}", PROF)
            self.assertEqual(texte, f"Réponse\n\nQuestions restantes sur 24 h : {14 - i}/15")
        self.assertEqual(self.client.appels, 14)
        self.assertEqual(self.etat.quota.utilisees("prof"), 14)

    def test_a_la_limite_la_16e_est_refusee(self):
        for i in range(15):
            self.assertNotIn("Limite atteinte", app.interroger(f"q{i}", PROF))
        seizieme = app.interroger("q15", PROF)
        self.assertTrue(seizieme.startswith("Limite atteinte : 15 questions par 24 h."))
        self.assertNotIn("Questions restantes", seizieme)
        self.assertEqual(self.client.appels, 15)

    def test_aucun_appel_api_quand_la_question_est_refusee(self):
        for i in range(15):
            app.interroger(f"q{i}", PROF)
        self.assertEqual(self.client.appels, 15)
        for _ in range(5):
            texte = app.interroger("encore une", PROF)
            self.assertTrue(texte.startswith("Limite atteinte : 15 questions par 24 h."))
        self.assertEqual(self.client.appels, 15)

    def test_message_avec_le_temps_restant(self):
        app.interroger("la plus ancienne", PROF)
        self.horloge.t = DEBUT + 3600
        for i in range(14):
            app.interroger(f"q{i}", PROF)
        self.horloge.t = DEBUT + JOUR - (2 * 3600 + 30 * 60)  # il reste 2 h 30 min
        self.assertEqual(
            app.interroger("refusee", PROF),
            "Limite atteinte : 15 questions par 24 h. Réessayez dans 2 h 30 min.",
        )
        self.horloge.t = DEBUT + JOUR - 30  # 30 s : arrondi a la minute superieure
        self.assertEqual(
            app.interroger("refusee", PROF),
            "Limite atteinte : 15 questions par 24 h. Réessayez dans 0 h 1 min.",
        )
        self.assertEqual(app.message_limite(15, 3 * 3600 + 59), "Limite atteinte : 15 questions par 24 h. Réessayez dans 3 h 1 min.")

    def test_glissement_de_la_fenetre(self):
        for i in range(15):
            self.horloge.t = DEBUT + i * 60
            app.interroger(f"q{i}", PROF)
        self.horloge.t = DEBUT + JOUR - 1
        self.assertTrue(app.interroger("trop tot", PROF).startswith("Limite atteinte"))
        self.horloge.t = DEBUT + JOUR  # la premiere sort de la fenetre
        self.assertTrue(app.interroger("ok", PROF).endswith("Questions restantes sur 24 h : 0/15"))
        self.assertTrue(app.interroger("pas encore", PROF).startswith("Limite atteinte"))
        self.horloge.t = DEBUT + JOUR + 60  # la deuxieme sort a son tour
        self.assertTrue(app.interroger("ok", PROF).endswith("0/15"))
        self.assertEqual(self.client.appels, 17)

    def test_admin_illimite(self):
        for i in range(100):
            self.assertEqual(app.interroger(f"q{i}", ADMIN), "Réponse")
        self.assertEqual(self.client.appels, 100)
        self.assertEqual(self.etat.quota.utilisees("admin"), 0)

    def test_utilisateur_sans_role_refuse(self):
        for requete in (None, gr.Request(username=None), gr.Request(username="inconnu")):
            with self.subTest(requete=getattr(requete, "username", "aucune")):
                texte = app.interroger("question", requete)
                self.assertTrue(texte.startswith("Erreur : accès refusé"))
        self.assertEqual(self.client.appels, 0)

    def test_questions_invalides_non_comptees(self):
        for question in ("", "   ", "a" * 1001, None):
            with self.subTest(longueur=len(question or "")):
                self.assertTrue(app.interroger(question, PROF).startswith("Erreur :"))
        self.assertEqual(self.etat.quota.utilisees("prof"), 0)
        self.assertEqual(self.client.appels, 0)
        self.assertTrue(app.interroger("a" * 1000, PROF).endswith("14/15"))

    def test_plusieurs_threads_ne_depassent_jamais_la_limite(self):
        nombre = 60
        barriere = threading.Barrier(nombre)
        resultats = []
        verrou = threading.Lock()

        def poser(i):
            barriere.wait()
            texte = app.interroger(f"q{i}", PROF)
            with verrou:
                resultats.append(texte)

        fils = [threading.Thread(target=poser, args=(i,)) for i in range(nombre)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        acceptees = [t for t in resultats if not t.startswith("Limite atteinte")]
        self.assertEqual(len(resultats), nombre)
        self.assertEqual(len(acceptees), 15)
        self.assertEqual(self.client.appels, 15)
        restantes = sorted(int(t.rsplit(": ", 1)[1].split("/")[0]) for t in acceptees)
        self.assertEqual(restantes, list(range(15)))

    def test_quota_seul_en_parallele(self):
        quota = app.Quota(3, self.horloge)
        barriere = threading.Barrier(20)
        acceptees = []

        def reserver():
            barriere.wait()
            if quota.reserver("prof").acceptee:
                acceptees.append(1)

        fils = [threading.Thread(target=reserver) for _ in range(20)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        self.assertEqual(len(acceptees), 3)


class TestLimiteVariable(unittest.TestCase):
    def test_valeur_par_defaut_et_valeurs_valides(self):
        env = {"BOBOTRUN_USER_PASSWORD": MDP["prof"], "BOBOTRUN_ADMIN_PASSWORD": MDP["admin"]}
        self.assertEqual(app.lire_configuration(env).limite, 15)
        for texte, attendu in (("1", 1), ("1000", 1000), (" 20 ", 20), ("007", 7)):
            with self.subTest(valeur=texte):
                self.assertEqual(app.lire_configuration(dict(env, BOBOTRUN_USER_DAILY_LIMIT=texte)).limite, attendu)

    def test_valeur_invalide_refusee_sans_afficher_la_valeur(self):
        env = {"BOBOTRUN_USER_PASSWORD": MDP["prof"], "BOBOTRUN_ADMIN_PASSWORD": MDP["admin"]}
        for texte in ("0", "1001", "-3", "1.5", "abc", "", "15x", "99999", "١٢"):
            with self.subTest(valeur=texte):
                with self.assertRaises(app.ErreurConfiguration) as contexte:
                    app.lire_configuration(dict(env, BOBOTRUN_USER_DAILY_LIMIT=texte))
                message = str(contexte.exception)
                self.assertIn("BOBOTRUN_USER_DAILY_LIMIT", message)
                if texte.strip():
                    self.assertNotIn(texte.strip(), message.replace("1000", ""))

    def test_main_refuse_une_limite_invalide(self):
        env = {"BOBOTRUN_USER_PASSWORD": MDP["prof"], "BOBOTRUN_ADMIN_PASSWORD": MDP["admin"],
               "BOBOTRUN_USER_DAILY_LIMIT": "beaucoup"}
        with mock.patch("sys.stderr"), mock.patch.object(gr.Blocks, "launch") as launch:
            self.assertEqual(app.main(env), 2)
        launch.assert_not_called()


class TestSansConnexion(unittest.TestCase):
    def test_aucune_limite_quand_la_connexion_est_desactivee(self):
        client = FauxClient()
        etat = app.construire_etat(app.lire_configuration({}), FausseHorloge())
        self.assertIsNone(etat.quota)
        with mock.patch.object(app, "ETAT", etat), mock.patch("app.requests.post", client):
            for i in range(50):
                self.assertEqual(app.interroger(f"q{i}"), "Réponse")
                self.assertEqual(app.interroger(f"r{i}", PROF), "Réponse")
        self.assertEqual(client.appels, 100)

    def test_etat_par_defaut_sans_connexion(self):
        self.assertFalse(app.ETAT.connexion_active)
        self.assertIsNone(app.ETAT.quota)
        self.assertFalse(app.ETAT.journal_actif)


class TestJournalEtRechargement(BaseQuota):
    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        self.dossier = Path(self._dossier.name)
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self._dossier.cleanup()

    def configuration(self, limite=15):
        return app.Configuration(mots_de_passe=MDP, limite=limite, dossier_donnees=str(self.dossier))

    def test_statut_limite_journalise_et_non_compte(self):
        self.installer(self.configuration(limite=2))
        app.interroger("q1", PROF)
        app.interroger("q2", PROF)
        app.interroger("q3", PROF)
        statuts = [e["statut"] for e in self.etat.journal_usage.lire()]
        self.assertEqual(statuts, ["ok", "ok", "limite"])
        # Redemarrage : seuls « ok » et « erreur » comptent.
        self.installer(self.configuration(limite=3))
        self.assertEqual(self.etat.quota.utilisees("prof"), 2)

    def test_rechargement_depuis_le_journal(self):
        journal = JournalJsonl(self.dossier / "usage.jsonl", self.horloge)
        def ligne(decalage, utilisateur="prof", statut="ok"):
            journal.ajouter({"horodatage": horodatage_utc(DEBUT - decalage), "utilisateur": utilisateur,
                             "question": "q", "duree_ms": 1, "statut": statut})
        for decalage in (60, 3600, 5 * 3600):
            ligne(decalage)
        ligne(7200, statut="erreur")
        ligne(100, statut="limite")          # ne compte pas
        ligne(JOUR + 60)                     # hors fenetre
        ligne(30, utilisateur="admin")       # admin : sans limite
        ligne(30, utilisateur=None)          # sans connexion
        self.installer(self.configuration())
        self.assertEqual(self.etat.quota.utilisees("prof"), 4)
        self.assertTrue(app.interroger("question", PROF).endswith("10/15"))
        _, usage = app.contenu_admin(ADMIN)
        self.assertTrue(usage.startswith("prof : 5 utilisées / 15 sur les dernières 24 h\n\n"))

    def test_sans_journal_compteur_en_memoire_seulement(self):
        self.installer(app.Configuration(mots_de_passe=MDP, limite=15))
        app.interroger("q", PROF)
        self.assertEqual(self.etat.quota.utilisees("prof"), 1)
        self.installer(app.Configuration(mots_de_passe=MDP, limite=15))  # « redemarrage »
        self.assertEqual(self.etat.quota.utilisees("prof"), 0)
        _, usage = app.contenu_admin(ADMIN)
        self.assertEqual(usage, "prof : 0 utilisées / 15 sur les dernières 24 h\n\nJournal désactivé")

    def test_ligne_d_usage(self):
        self.installer(self.configuration())
        app.interroger("Combien font 2+2 ?", PROF)
        entree = self.etat.journal_usage.lire()[0]
        self.assertEqual(entree["utilisateur"], "prof")
        self.assertEqual(entree["question"], "Combien font 2+2 ?")
        self.assertEqual(entree["statut"], "ok")
        self.assertEqual(entree["horodatage"], horodatage_utc(DEBUT))
        self.assertIsInstance(entree["duree_ms"], int)

    def test_statut_erreur(self):
        self.installer(self.configuration())
        with mock.patch("app.requests.post", side_effect=app.requests.exceptions.ConnectionError()):
            texte = app.interroger("q", PROF)
        self.assertTrue(texte.startswith("Erreur :"))
        self.assertTrue(texte.endswith("14/15"))
        self.assertEqual(self.etat.journal_usage.lire()[0]["statut"], "erreur")


if __name__ == "__main__":
    unittest.main()
