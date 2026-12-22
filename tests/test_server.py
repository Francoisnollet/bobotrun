"""Tests du serveur avec le client de test FastAPI et un faux agent (aucun reseau, aucune cle)."""

import unittest

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from server import creer_app


class FauxAgent:
    def __init__(self, texte="Réponse factice", erreur=None):
        self.texte = texte
        self.erreur = erreur

    def invoke(self, entree, config=None):
        if self.erreur is not None:
            raise self.erreur
        return {"messages": [AIMessage(content=self.texte)]}


class TestServeur(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(creer_app(agent=FauxAgent("bonjour")))

    def test_invoke(self):
        reponse = self.client.post("/invoke", json={"input": "x"})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.json()["output"], "bonjour")

    def test_autres_routes_fermees(self):
        self.assertEqual(self.client.post("/batch", json={"inputs": ["x"]}).status_code, 404)
        self.assertEqual(self.client.post("/stream", json={"input": "x"}).status_code, 404)
        self.assertEqual(self.client.get("/playground/").status_code, 404)

    def test_documentation_fermee(self):
        for chemin in ("/docs", "/redoc", "/openapi.json"):
            with self.subTest(chemin=chemin):
                self.assertEqual(self.client.get(chemin).status_code, 404)

    def test_corps_incorrect(self):
        reponse = self.client.post("/invoke", json={"mauvais": "champ"})
        self.assertEqual(reponse.status_code, 422)

    def test_agent_qui_plante(self):
        client = TestClient(creer_app(agent=FauxAgent(erreur=ValueError("detail interne"))))
        reponse = client.post("/invoke", json={"input": "x"})
        self.assertEqual(reponse.status_code, 200)
        sortie = reponse.json()["output"]
        self.assertTrue(sortie.startswith("Erreur"))
        self.assertNotIn("detail interne", sortie)


if __name__ == "__main__":
    unittest.main()
