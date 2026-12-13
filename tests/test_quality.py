import unittest

from second_brain.quality import assess_extraction, assess_note, validate_support_quotes


class ExtractionQualityTest(unittest.TestCase):
    def test_empty_extraction_needs_review(self):
        result = assess_extraction(" \n", "text/plain")
        self.assertIn("La extracción no contiene texto.", result["warnings"])
        self.assertTrue(result["needs_review"])
        self.assertIsNone(result["pages"])

    def test_sparse_pdf_is_flagged_but_short_plain_text_is_not(self):
        pdf = assess_extraction("Resumen breve.", "application/pdf")
        chat = assess_extraction("Vale, gracias.", "text/plain")
        self.assertTrue(any("poco texto" in warning for warning in pdf["warnings"]))
        self.assertFalse(chat["warnings"])

    def test_replacement_character_is_reported(self):
        result = assess_extraction("Hola � mundo", "text/plain")
        self.assertTrue(any("reemplazo" in warning for warning in result["warnings"]))

    def test_partial_page_coverage_is_reported_without_leaking_page_text(self):
        result = assess_extraction(
            "Contenido de la página uno.", "application/pdf",
            metadata={"pages": [{"page": 1, "text": "Contenido de la página uno."}, {"page": 2, "text": ""}]},
        )
        self.assertEqual(result["pages"], 2)
        self.assertEqual(result["page_coverage"], {"reported": 2, "with_text": 1, "empty": 1, "page_numbers": [1, 2]})
        self.assertTrue(any("páginas declaradas" in warning for warning in result["warnings"]))
        self.assertNotIn("Contenido de la página uno", str(result))

    def test_page_count_uses_form_feed_only_when_present(self):
        self.assertEqual(assess_extraction("uno\fdos", "text/plain")["pages"], 2)
        self.assertIsNone(assess_extraction("uno dos", "text/plain")["pages"])

    def test_formula_loss_is_not_guessed(self):
        result = assess_extraction("Ingresos\n100", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertFalse(any("fórmula" in warning.lower() for warning in result["warnings"]))


class NoteQualityTest(unittest.TestCase):
    def test_metadata_partial_and_missing_support_are_reported(self):
        result = assess_note(
            "La nota afirma algo.", "user_position",
            [{"entity": "e1", "revision": "r1", "access": "metadata"},
             {"entity": "e2", "revision": "r2", "access": "excerpt"}],
            [],
        )
        self.assertEqual(len(result["warnings"]), 2)
        self.assertTrue(result["needs_review"])
        self.assertFalse(result["entailment_checked"])

    def test_excerpt_read_is_not_a_partial_extraction(self):
        support = {'payload': {'text': 'Complete source', 'status': 'extracted'}}
        self.assertFalse(assess_note('note', 'synthesis', [{'access': 'excerpt'}], [support])['needs_review'])
        support['payload']['extraction'] = {'quality': {'needs_review': True}}
        self.assertTrue(assess_note('note', 'synthesis', [{'access': 'excerpt'}], [support])['needs_review'])

    def test_quotes_require_exact_revision_field_and_offset(self):
        supports = [{"entity": "source", "id": "rev-1", "payload": {"text": "Empieza por actuar; luego llega la motivación."}}]
        claim = {"text": "Actuar puede preceder a la motivación.", "entity": "source", "revision": "rev-1",
                 "quote": "Empieza por actuar", "field": "text", "offset": 0}
        self.assertTrue(validate_support_quotes([claim], supports)["valid"])
        outside = validate_support_quotes([{**claim, "offset": 1}], supports)
        wrong_revision = validate_support_quotes([{**claim, "revision": "rev-2"}], supports)
        self.assertFalse(outside["valid"])
        self.assertIn("offset", outside["errors"][0])
        self.assertFalse(wrong_revision["valid"])
        self.assertIn("revisión", wrong_revision["errors"][0])
        self.assertFalse(validate_support_quotes([claim], supports)["entailment_checked"])


if __name__ == "__main__":
    unittest.main()
