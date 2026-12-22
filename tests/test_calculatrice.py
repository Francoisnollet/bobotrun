"""Tests de la calculatrice (aucun reseau, aucune cle)."""

import unittest

from agent import calculatrice


def calculer(expression):
    return calculatrice.invoke({"expression": expression})


class TestCalculatriceSucces(unittest.TestCase):
    def test_priorite_des_operations(self):
        self.assertEqual(calculer("2+3*4"), "14")

    def test_parentheses_et_puissance(self):
        self.assertEqual(calculer("(1+2)**3"), "27")

    def test_chapeau_converti_en_puissance(self):
        self.assertEqual(calculer("2^10"), "1024")

    def test_division_negative(self):
        self.assertEqual(calculer("-5/2"), "-2.5")

    def test_exposant_100_limite_incluse(self):
        self.assertEqual(calculer("2**100"), str(2**100))

    def test_exemple_de_l_interface_2_chapeau_100(self):
        # Exemple affiche dans l'interface : accepte et exact.
        self.assertEqual(calculer("2^100"), "1267650600228229401496703205376")
        self.assertEqual(calculer("2^100"), str(2**100))

    def test_expression_de_100_caracteres_acceptee(self):
        expression = "1" * 100  # environ 1,1 x 10**99 : sous la limite de 10**100
        self.assertEqual(len(expression), 100)
        self.assertEqual(calculer(expression), expression)


class TestCalculatriceRefus(unittest.TestCase):
    # (expression, fragment attendu dans le message d'erreur)
    CAS = [
        ("1/0", "division par zéro"),
        ("0**-1", "division par zéro"),
        ("bonjour", "non arithmétique"),
        ("__import__('os')", "non arithmétique"),
        ("abs(-1)", "non arithmétique"),
        ("", "vide"),
        ("   ", "vide"),
        ("1+" * 50 + "1", "trop longue"),
        ("2**101", "exposant trop grand"),
        ("9**9**9", "exposant trop grand"),
        ("10**1000", "exposant trop grand"),
        ("10**100*10", "résultat trop grand"),
        ("True+1", "non arithmétique"),
        ("(-8)**(1/3)", "non réel"),
        ("1+", "mal formée"),
        ("1e999", "résultat trop grand"),
    ]

    def test_chaine_de_101_caracteres(self):
        self.assertEqual(len("1+" * 50 + "1"), 101)

    def test_refus(self):
        for expression, fragment in self.CAS:
            with self.subTest(expression=expression):
                resultat = calculer(expression)
                self.assertIsInstance(resultat, str)
                self.assertTrue(resultat.startswith("Erreur :"), resultat)
                self.assertIn(fragment, resultat)


if __name__ == "__main__":
    unittest.main()
