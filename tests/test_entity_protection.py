"""Offline entity-protection examples with invented text and identifiers."""

from pathlib import Path
import sys
import unittest


# Import the standalone module without loading the package's tau2 registration.
repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root / "taubabel" / "src" / "taubabel"))
try:
    from entity_protect import protect, restore
finally:
    # Leave the top-level analysis package visible to the rest of the suite.
    sys.path.pop(0)


class EntityProtectionTest(unittest.TestCase):
    def test_round_trip_after_reordering_translated_text(self):
        name = "Fablewick"
        order = "#W0000000"
        source = f"Label for {name}: {order}. Copy: {order}."
        protected = protect(source, extra_literals=[name])

        self.assertCountEqual(protected.mapping.values(), [name, order])
        tokens = {value: token for token, value in protected.mapping.items()}
        self.assertEqual(
            protected.text,
            f"Label for {tokens[name]}: {tokens[order]}. Copy: {tokens[order]}.",
        )
        translated = f"Copie : {tokens[order]}. Étiquette {tokens[name]} : {tokens[order]}."
        restored, issues = restore(translated, protected.mapping)
        self.assertEqual(restored, f"Copie : {order}. Étiquette {name} : {order}.")
        self.assertEqual(issues, [])

    def test_missing_placeholder_is_reported(self):
        protected = protect("Example: #W0000000.")
        restored, issues = restore("Exemple incomplet.", protected.mapping)
        self.assertEqual(restored, "Exemple incomplet.")
        self.assertEqual(len(issues), 1)
        self.assertIn("#W0000000", issues[0])
