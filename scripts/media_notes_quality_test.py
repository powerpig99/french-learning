"""Run with: python3 -m unittest discover -s scripts -p 'media_*_test.py'"""

import unittest

import media_notes_quality as q


def drill(correct_len, other_len):
    return {"options": ["a" * correct_len, "b" * other_len, "c" * other_len], "correct": 0}


class QualityTests(unittest.TestCase):
    def test_option_balance(self):
        self.assertTrue(q.check_option_balance([drill(90, 45)] * 10))
        self.assertTrue(q.check_option_balance([drill(41, 40)] * 10))
        self.assertFalse(q.check_option_balance([drill(41, 40)] * 3 + [drill(39, 40)] * 7))
        self.assertFalse(q.check_option_balance([drill(90, 45)]))

    def test_reductions(self):
        for spoken, standard in [
            ("Je sais pas.", "Je ne sais pas."),
            ("T'as vu ?", "Tu as vu ?"),
            ("Y'a du monde.", "Il y a du monde."),
            ("Faut partir.", "Il faut partir."),
            ("J'suis là.", "Je suis là."),
        ]:
            self.assertTrue(q.detect_reduction(spoken, standard), spoken)
        for spoken, standard in [
            ("Je veux bien que ça marche.", "J'admets que cela fonctionne."),
            ("J'ai gentiment demandé à partir.", "N'y tenant plus, j'ai poliment sollicité mon départ."),
            ("Tu t'es trompé.", "Vous vous êtes trompé."),
            ("Il y a du monde ici.", "La foule est dense ici."),
        ]:
            self.assertIsNone(q.detect_reduction(spoken, standard), spoken)
        self.assertTrue(q.show_standard({"spoken": "a", "standard": "b", "show_standard": True}))

    def test_near_duplicates(self):
        self.assertEqual(q.term_keys("une ambiance"), q.term_keys("l'ambiance"))
        self.assertEqual(q.term_keys("avoir du mal à"), q.term_keys("avoir du mal (à)"))
        self.assertTrue(q.term_keys("choper") & q.term_keys("attraper / choper"))

    def test_levels(self):
        lex = {"maison": 500.0, "col": 20.0, "perchoir": 0.5}
        self.assertEqual(q.vocab_level({"term": "la maison"}, lex)["level"], "A2")
        self.assertEqual(q.vocab_level({"term": "un col"}, lex)["level"], "B1")
        self.assertEqual(q.vocab_level({"term": "un perchoir"}, lex)["level"], "B2+")


if __name__ == "__main__":
    unittest.main()
