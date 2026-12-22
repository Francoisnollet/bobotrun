"""Lanceur bobotrun : demarre l'API (server.py) puis l'interface (app.py).

- Chaque programme est un sous-processus lance avec l'interpreteur Python
  courant (sys.executable), sans shell.
- Si l'un des deux s'arrete, l'autre est termine et le lanceur quitte avec
  un code non nul.
- Un SIGTERM (docker stop) ou Ctrl+C termine les deux proprement.
"""

import signal
import subprocess
import sys
import threading
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
COMMANDES = [
    ("serveur API (server.py, port 8000)", [sys.executable, str(DOSSIER / "server.py")]),
    ("interface Gradio (app.py, port 7860)", [sys.executable, str(DOSSIER / "app.py")]),
]
INTERVALLE_SECONDES = 0.5
DELAI_ARRET_SECONDES = 10


def ecrire(message):
    print(f"[bobotrun] {message}", flush=True)


class Lanceur:
    """Surveille une liste de commandes (nom, commande) : si l'une s'arrete, tout s'arrete."""

    def __init__(self, commandes, ecrire=ecrire, intervalle=INTERVALLE_SECONDES,
                 delai_arret=DELAI_ARRET_SECONDES):
        self.commandes = list(commandes)
        self.ecrire = ecrire
        self.intervalle = intervalle
        self.delai_arret = delai_arret
        self.processus = []
        self.arret_demande = threading.Event()

    def demander_arret(self, signum=None, frame=None):
        """Gestionnaire de signal : demande l'arret des deux programmes."""
        self.arret_demande.set()

    def demarrer(self):
        for nom, commande in self.commandes:
            self.ecrire(f"Démarrage : {nom}")
            self.processus.append((nom, subprocess.Popen(commande)))

    def terminer_tous(self):
        for _nom, processus in self.processus:
            if processus.poll() is None:
                processus.terminate()
        for _nom, processus in self.processus:
            try:
                processus.wait(timeout=self.delai_arret)
            except subprocess.TimeoutExpired:
                processus.kill()
                processus.wait()

    def executer(self):
        """Lance les commandes et attend. Renvoie 0 si l'arret a ete demande, sinon un code non nul."""
        try:
            self.demarrer()
            while True:
                for nom, processus in self.processus:
                    code = processus.poll()
                    if code is not None:
                        self.ecrire(f"{nom} s'est arrêté (code {code}) : arrêt de l'ensemble.")
                        return code if code > 0 else 1
                if self.arret_demande.wait(self.intervalle):
                    self.ecrire("Arrêt demandé : arrêt des deux programmes.")
                    return 0
        finally:
            self.terminer_tous()
            self.ecrire("Arrêté.")


def installer_signaux(lanceur):
    signal.signal(signal.SIGTERM, lanceur.demander_arret)
    signal.signal(signal.SIGINT, lanceur.demander_arret)


def main():
    lanceur = Lanceur(COMMANDES)
    installer_signaux(lanceur)
    ecrire("Lancement de bobotrun.")
    return lanceur.executer()


if __name__ == "__main__":
    sys.exit(main())
