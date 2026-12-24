"""Tests des journaux (trace.jsonl, usage.jsonl) et de l'extraction du parcours.

Tout se passe dans des dossiers temporaires crees par les tests ; horloge simulee ;
aucun reseau. Les seuls fichiers lus sont ceux que les tests ont ecrits.
"""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import agent
import app
from agent import JournalJsonl, extraire_etapes, horodatage_utc, repondre

JOUR = 24 * 3600
DEBUT = 1_800_000_000.0  # instant fixe (janvier 2027)


class FausseHorloge:
    def __init__(self, t=DEBUT):
        self.t = t

    def __call__(self):
        return self.t


def lignes_json(chemin):
    texte = Path(chemin).read_text(encoding="utf-8")
    return [json.loads(l) for l in texte.split("\n") if l.strip()]


def ecrire_brut(chemin, entrees):
    with open(chemin, "w", encoding="utf-8", newline="\n") as f:
        for entree in entrees:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")


class FauxAgentOutils:
    """Imite un agent qui appelle la calculatrice puis repond."""

    def __init__(self, messages=None, erreur=None):
        self.messages = messages
        self.erreur = erreur

    def invoke(self, entree, config=None):
        if self.erreur is not None:
            raise self.erreur
        if self.messages is not None:
            return {"messages": self.messages}
        return {"messages": [
            HumanMessage(content="q"),
            AIMessage(content="", tool_calls=[
                {"name": "calculatrice", "args": {"expression": "(17*23)**2"}, "id": "a1"},
            ]),
            ToolMessage(content="152881", tool_call_id="a1", name="calculatrice"),
            AIMessage(content="Cela fait 152 881."),
        ]}


class TestDossierTemporaire(unittest.TestCase):
    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        self.dossier = Path(self._dossier.name)
        self.horloge = FausseHorloge()
        self.stderr = io.StringIO()

    def tearDown(self):
        self._dossier.cleanup()

    def journal(self, nom="j.jsonl"):
        return JournalJsonl(self.dossier / nom, self.horloge, self.stderr)


class TestJournalJsonl(TestDossierTemporaire):
    def test_une_ligne_json_par_ajout_en_mode_ajout(self):
        journal = self.journal()
        self.assertTrue(journal.ajouter({"horodatage": horodatage_utc(DEBUT), "n": 1}))
        self.assertTrue(journal.ajouter({"horodatage": horodatage_utc(DEBUT), "n": 2, "t": "a\nb"}))
        octets = (self.dossier / "j.jsonl").read_bytes()
        self.assertNotIn(b"\r\n", octets)
        self.assertEqual(octets.count(b"\n"), 2)
        self.assertEqual([e["n"] for e in lignes_json(self.dossier / "j.jsonl")], [1, 2])
        self.assertEqual(journal.lire()[1]["t"], "a\nb")

    def test_une_seule_ecriture_par_ligne(self):
        journal = self.journal()
        ecritures = []
        vrai_open = open

        def open_espion(*args, **kwargs):
            fichier = vrai_open(*args, **kwargs)
            ecrire = fichier.write

            def write(texte):
                ecritures.append(texte)
                return ecrire(texte)

            fichier.write = write
            return fichier

        with mock.patch("builtins.open", open_espion):
            journal.ajouter({"horodatage": horodatage_utc(DEBUT), "q": "x" * 50})
        self.assertEqual(len(ecritures), 1)
        self.assertTrue(ecritures[0].endswith("\n"))

    def test_horodatage_utc(self):
        self.assertEqual(horodatage_utc(0), "1970-01-01T00:00:00+00:00")

    def test_retention_30_jours_au_demarrage(self):
        chemin = self.dossier / "j.jsonl"
        ecrire_brut(chemin, [
            {"horodatage": horodatage_utc(DEBUT - 31 * JOUR), "n": "vieux"},
            {"horodatage": horodatage_utc(DEBUT - 30 * JOUR + 60), "n": "limite"},
            {"horodatage": "illisible", "n": "sans date"},
            {"n": "sans horodatage"},
            {"horodatage": horodatage_utc(DEBUT - 3600), "n": "recent"},
        ])
        self.journal().demarrer()
        self.assertEqual([e["n"] for e in lignes_json(chemin)], ["limite", "recent"])
        self.assertEqual([p.name for p in self.dossier.iterdir()], ["j.jsonl"])  # temporaire remplace

    def test_plafond_2000_lignes(self):
        chemin = self.dossier / "j.jsonl"
        ecrire_brut(chemin, [{"horodatage": horodatage_utc(DEBUT - 10), "n": i} for i in range(2500)])
        self.journal().demarrer()
        entrees = lignes_json(chemin)
        self.assertEqual(len(entrees), 2000)
        self.assertEqual(entrees[0]["n"], 500)
        self.assertEqual(entrees[-1]["n"], 2499)

    def test_nettoyage_toutes_les_100_ecritures(self):
        chemin = self.dossier / "j.jsonl"
        ecrire_brut(chemin, [{"horodatage": horodatage_utc(DEBUT - 40 * JOUR), "n": "vieux"}] * 5)
        journal = self.journal()  # pas de demarrer() : seul le nettoyage periodique agit
        for i in range(99):
            journal.ajouter({"horodatage": horodatage_utc(DEBUT), "n": i})
        self.assertEqual(len(lignes_json(chemin)), 5 + 99)
        journal.ajouter({"horodatage": horodatage_utc(DEBUT), "n": 99})
        entrees = lignes_json(chemin)
        self.assertEqual(len(entrees), 100)
        self.assertNotIn("vieux", [e["n"] for e in entrees])

    def test_dossier_non_accessible_sans_plantage_un_seul_avertissement(self):
        bloqueur = self.dossier / "fichier"
        bloqueur.write_text("x", encoding="utf-8")
        journal = JournalJsonl(bloqueur / "sous" / "j.jsonl", self.horloge, self.stderr)
        for _ in range(3):
            self.assertFalse(journal.ajouter({"horodatage": horodatage_utc(DEBUT), "q": "contenu-prive"}))
        journal.demarrer()
        self.assertEqual(journal.lire(), [])
        sortie = self.stderr.getvalue()
        self.assertEqual(sortie.count("\n"), 1)
        self.assertIn("avertissement", sortie)
        self.assertNotIn("contenu-prive", sortie)

    def test_journal_desactive_sans_variable(self):
        env = {k: v for k, v in os.environ.items() if k != "BOBOTRUN_DATA_DIR"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIsNone(agent.journal_depuis_env(agent.FICHIER_TRACE))
            with mock.patch.object(agent.JournalJsonl, "ajouter") as ajouter:
                self.assertEqual(repondre(FauxAgentOutils(), "Combien ?"), "Cela fait 152 881.")
            ajouter.assert_not_called()
            etat = app.construire_etat(app.lire_configuration({}))
        self.assertIsNone(etat.journal_usage)
        self.assertFalse(etat.journal_actif)
        self.assertEqual(app.texte_parcours(etat), "Journal désactivé")
        self.assertEqual(app.texte_usage(etat), "Journal désactivé")
        self.assertEqual(list(self.dossier.iterdir()), [])

    def test_journal_active_par_la_variable(self):
        with mock.patch.dict(os.environ, {"BOBOTRUN_DATA_DIR": str(self.dossier)}):
            repondre(FauxAgentOutils(), "Combien font (17 * 23)^2 ?")
        entrees = lignes_json(self.dossier / "trace.jsonl")
        self.assertEqual(len(entrees), 1)
        self.assertEqual(entrees[0]["question"], "Combien font (17 * 23)^2 ?")


class TestParcours(TestDossierTemporaire):
    def test_extraction_appels_et_resultats(self):
        etapes = extraire_etapes(FauxAgentOutils().invoke({}))
        self.assertEqual(etapes, [
            {"outil": "calculatrice", "arguments": '{"expression": "(17*23)**2"}'},
            {"outil": "calculatrice", "resultat": "152881"},
        ])

    def test_sans_outil(self):
        self.assertEqual(extraire_etapes({"messages": [HumanMessage("q"), AIMessage("r")]}), [])

    def test_structure_inattendue(self):
        for resultat in (None, {}, {"messages": "texte"}, {"messages": ({"a": 1},)}, 42):
            with self.subTest(resultat=resultat):
                self.assertIsNone(extraire_etapes(resultat))

    def test_troncatures(self):
        messages = [
            AIMessage(content="", tool_calls=[{"name": "calculatrice", "args": {"expression": "9" * 1000}, "id": "b"}]),
            ToolMessage(content="8" * 1000, tool_call_id="b", name="calculatrice"),
            AIMessage(content="R" * 2000),
        ]
        journal = self.journal("trace.jsonl")
        repondre(FauxAgentOutils(messages), "Q" * 1000, journal=journal)
        entree = journal.lire()[0]
        self.assertEqual(len(entree["question"]), 500)
        self.assertEqual(len(entree["reponse"]), 500)
        self.assertEqual(len(entree["etapes"][0]["arguments"]), 300)
        self.assertEqual(len(entree["etapes"][1]["resultat"]), 300)
        self.assertTrue(entree["reponse"].endswith("…"))

    def test_ligne_de_trace_complete(self):
        journal = self.journal("trace.jsonl")
        texte = repondre(FauxAgentOutils(), "Combien ?", journal=journal)
        self.assertEqual(texte, "Cela fait 152 881.")
        entree = journal.lire()[0]
        self.assertEqual(
            set(entree), {"horodatage", "question", "etapes", "reponse", "duree_ms", "erreur"}
        )
        self.assertEqual(entree["horodatage"], horodatage_utc(DEBUT))
        self.assertIsInstance(entree["duree_ms"], int)
        self.assertIsNone(entree["erreur"])

    def test_structure_inattendue_seule_la_reponse_est_journalisee(self):
        class Dernier:
            text = "Réponse finale"

        class Sequence:
            def __getitem__(self, i):
                return Dernier()

        journal = self.journal("trace.jsonl")
        self.assertEqual(repondre(FauxAgentOutils(Sequence()), "q", journal=journal), "Réponse finale")
        entree = journal.lire()[0]
        self.assertNotIn("etapes", entree)
        self.assertEqual(entree["reponse"], "Réponse finale")

    def test_type_d_erreur_journalise(self):
        journal = self.journal("trace.jsonl")
        texte = repondre(FauxAgentOutils(erreur=ValueError("detail interne")), "q", journal=journal)
        self.assertTrue(texte.startswith("Erreur :"))
        entree = journal.lire()[0]
        self.assertEqual(entree["erreur"], "ValueError")
        self.assertNotIn("detail interne", json.dumps(entree))

    def test_repondre_ne_leve_jamais_a_cause_du_journal(self):
        journal = mock.Mock()
        journal.maintenant.return_value = DEBUT
        journal.ajouter.side_effect = RuntimeError("panne du journal")
        self.assertEqual(repondre(FauxAgentOutils(), "q", journal=journal), "Cela fait 152 881.")
        journal.maintenant.side_effect = RuntimeError("panne de l'horloge")
        self.assertEqual(repondre(FauxAgentOutils(), "q", journal=journal), "Cela fait 152 881.")


class TestAucunSecretDansLesJournaux(TestDossierTemporaire):
    def test_fausses_cles_absentes_des_deux_journaux(self):
        faux = {
            "GROQ_API_KEY": "fausse-cle-groq-0123456789",
            "TAVILY_API_KEY": "fausse-cle-tavily-0123456789",
            "BOBOTRUN_USER_PASSWORD": "faux-mot-de-passe-prof-123",
            "BOBOTRUN_ADMIN_PASSWORD": "faux-mot-de-passe-admin-456",
            "BOBOTRUN_DATA_DIR": str(self.dossier),
        }
        with mock.patch.dict(os.environ, faux):
            repondre(FauxAgentOutils(), "Combien font (17 * 23)^2 ?")
            etat = app.construire_etat(app.lire_configuration(), self.horloge)
            reponse = mock.Mock()
            reponse.json.return_value = {"output": "152 881"}
            with mock.patch.object(app, "ETAT", etat), mock.patch("app.requests.post", return_value=reponse):
                app.interroger("Combien font (17 * 23)^2 ?", app.gr.Request(username="prof"))
                app.interroger("Autre question", app.gr.Request(username="admin"))
        contenus = {nom: (self.dossier / nom).read_text(encoding="utf-8") for nom in ("trace.jsonl", "usage.jsonl")}
        for nom, contenu in contenus.items():
            self.assertTrue(contenu.strip(), f"{nom} vide")
            for variable, valeur in faux.items():
                if variable == "BOBOTRUN_DATA_DIR":
                    continue
                with self.subTest(fichier=nom, variable=variable):
                    self.assertFalse(valeur in contenu, f"{nom} contient {variable}")
        for entree in lignes_json(self.dossier / "usage.jsonl"):
            self.assertEqual(set(entree), {"horodatage", "utilisateur", "question", "duree_ms", "statut"})


if __name__ == "__main__":
    unittest.main()
