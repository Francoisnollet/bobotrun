"""Tests du frontend : requests.post est imite (aucun reseau)."""

import unittest
from pathlib import Path
from unittest import mock

import requests

import app


def fausse_reponse(code=200, donnees=None, erreur_json=None):
    reponse = mock.Mock()
    reponse.status_code = code
    if code >= 400:
        reponse.raise_for_status.side_effect = requests.exceptions.HTTPError(response=reponse)
    if erreur_json is not None:
        reponse.json.side_effect = erreur_json
    else:
        reponse.json.return_value = donnees
    return reponse


class TestInterroger(unittest.TestCase):
    @mock.patch("app.requests.post")
    def test_succes(self, post):
        post.return_value = fausse_reponse(donnees={"output": "Paris", "metadata": {}})
        self.assertEqual(app.interroger("Capitale ?"), "Paris")
        post.assert_called_once_with(
            app.API_URL + "/invoke", json={"input": "Capitale ?"}, timeout=120
        )

    @mock.patch("app.requests.post")
    def test_connexion_impossible(self, post):
        post.side_effect = requests.exceptions.ConnectionError("refus")
        resultat = app.interroger("q")
        self.assertTrue(resultat.startswith("Erreur :"))
        self.assertIn("joindre", resultat)

    @mock.patch("app.requests.post")
    def test_delai_depasse(self, post):
        post.side_effect = requests.exceptions.Timeout("trop long")
        resultat = app.interroger("q")
        self.assertTrue(resultat.startswith("Erreur :"))
        self.assertIn("trop de temps", resultat)

    @mock.patch("app.requests.post")
    def test_code_http_500(self, post):
        post.return_value = fausse_reponse(code=500)
        resultat = app.interroger("q")
        self.assertTrue(resultat.startswith("Erreur :"))
        self.assertIn("500", resultat)

    @mock.patch("app.requests.post")
    def test_json_invalide(self, post):
        post.return_value = fausse_reponse(
            erreur_json=requests.exceptions.JSONDecodeError("Expecting value", "<html>", 0)
        )
        resultat = app.interroger("q")
        self.assertTrue(resultat.startswith("Erreur :"))
        self.assertIn("JSON", resultat)

    @mock.patch("app.requests.post")
    def test_output_absent(self, post):
        post.return_value = fausse_reponse(donnees={"autre": 1})
        resultat = app.interroger("q")
        self.assertTrue(resultat.startswith("Erreur :"))
        self.assertIn("output", resultat)

    @mock.patch("app.requests.post")
    def test_question_vide(self, post):
        for question in ("", "  "):
            with self.subTest(question=question):
                self.assertTrue(app.interroger(question).startswith("Erreur :"))
        post.assert_not_called()

    def test_reponse_jamais_en_markdown_ou_html(self):
        source = Path(app.__file__).read_text(encoding="utf-8")
        self.assertNotIn("gr." + "Markdown", source)
        self.assertNotIn("gr." + "HTML", source)


if __name__ == "__main__":
    unittest.main()
