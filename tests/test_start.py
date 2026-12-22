"""Tests du lanceur avec de petites commandes Python factices (aucun reseau)."""

import signal
import sys
import threading
import time
import unittest
from pathlib import Path

import start

LONGUE = [sys.executable, "-c", "import time; time.sleep(60)"]


def courte(code):
    return [sys.executable, "-c", f"import sys; sys.exit({code})"]


class TestLanceur(unittest.TestCase):
    def setUp(self):
        self.messages = []
        self.lanceurs = []

    def tearDown(self):
        # Filet de securite : ne laisse aucun processus factice derriere soi.
        for lanceur in self.lanceurs:
            for _nom, processus in lanceur.processus:
                if processus.poll() is None:
                    processus.kill()
                    processus.wait()

    def nouveau(self, commandes):
        lanceur = start.Lanceur(commandes, ecrire=self.messages.append, intervalle=0.1, delai_arret=5)
        self.lanceurs.append(lanceur)
        return lanceur

    def lancer_en_fond(self, lanceur):
        resultat = []
        fil = threading.Thread(target=lambda: resultat.append(lanceur.executer()), daemon=True)
        fil.start()
        limite = time.monotonic() + 15
        while len(lanceur.processus) < len(lanceur.commandes) and time.monotonic() < limite:
            time.sleep(0.05)
        return fil, resultat

    def test_les_deux_tournent_puis_arret_demande(self):
        lanceur = self.nouveau([("a", LONGUE), ("b", LONGUE)])
        fil, resultat = self.lancer_en_fond(lanceur)
        time.sleep(1.0)
        self.assertTrue(fil.is_alive())
        self.assertEqual(len(lanceur.processus), 2)
        for _nom, processus in lanceur.processus:
            self.assertIsNone(processus.poll())
        lanceur.demander_arret()
        fil.join(timeout=15)
        self.assertFalse(fil.is_alive())
        self.assertEqual(resultat, [0])
        for _nom, processus in lanceur.processus:
            self.assertIsNotNone(processus.poll())

    def test_un_programme_s_arrete_l_autre_est_termine(self):
        lanceur = self.nouveau([("serveur", LONGUE), ("interface", courte(3))])
        code = lanceur.executer()
        self.assertEqual(code, 3)
        for _nom, processus in lanceur.processus:
            self.assertIsNotNone(processus.poll())
        self.assertTrue(any("interface s'est arrêté" in m for m in self.messages))

    def test_arret_avec_code_zero_donne_un_code_non_nul(self):
        lanceur = self.nouveau([("serveur", courte(0)), ("interface", LONGUE)])
        code = lanceur.executer()
        self.assertNotEqual(code, 0)
        for _nom, processus in lanceur.processus:
            self.assertIsNotNone(processus.poll())

    def test_sigterm_termine_les_deux(self):
        lanceur = self.nouveau([("a", LONGUE), ("b", LONGUE)])
        fil, resultat = self.lancer_en_fond(lanceur)
        time.sleep(0.5)
        # Simule la reception de SIGTERM : appelle le gestionnaire installe pour ce signal.
        lanceur.demander_arret(signal.SIGTERM, None)
        fil.join(timeout=15)
        self.assertFalse(fil.is_alive())
        self.assertEqual(resultat, [0])
        for _nom, processus in lanceur.processus:
            self.assertIsNotNone(processus.poll())
        self.assertTrue(any("Arrêt demandé" in m for m in self.messages))
        self.assertTrue(any("Arrêté" in m for m in self.messages))

    def test_installer_signaux(self):
        lanceur = self.nouveau([])
        ancien_term = signal.getsignal(signal.SIGTERM)
        ancien_int = signal.getsignal(signal.SIGINT)
        try:
            start.installer_signaux(lanceur)
            self.assertEqual(signal.getsignal(signal.SIGTERM), lanceur.demander_arret)
            self.assertEqual(signal.getsignal(signal.SIGINT), lanceur.demander_arret)
        finally:
            signal.signal(signal.SIGTERM, ancien_term)
            signal.signal(signal.SIGINT, ancien_int)


class TestCommandesReelles(unittest.TestCase):
    def test_commandes_sans_shell(self):
        self.assertEqual(len(start.COMMANDES), 2)
        (_n1, serveur), (_n2, interface) = start.COMMANDES
        self.assertEqual(serveur[0], sys.executable)
        self.assertEqual(Path(serveur[1]).name, "server.py")
        self.assertEqual(interface[0], sys.executable)
        self.assertEqual(Path(interface[1]).name, "app.py")
        source = Path(start.__file__).read_text(encoding="utf-8")
        self.assertNotIn("shell" + "=True", source)


if __name__ == "__main__":
    unittest.main()
