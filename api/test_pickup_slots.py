"""Tests de la génération de créneaux de retrait (Clique & Collecte, sans base).

Usage : docker exec quadrisigb-api python -m unittest test_pickup_slots.py
"""
import unittest
from datetime import date, time, datetime
from services.pickup_slots import generate_slots, slot_est_valide


class TestGenerateSlots(unittest.TestCase):
    def setUp(self):
        # Lundi 2026-06-22 → dimanche 2026-06-28
        self.lundi = date(2026, 6, 22)
        # Ouverture lundi (1) 10:00-12:00 ; mardi (2) 14:00-15:00
        self.horaires = {
            1: [(time(10, 0), time(12, 0))],
            2: [(time(14, 0), time(15, 0))],
        }

    def test_slots_lundi(self):
        slots = generate_slots(self.horaires, set(), self.lundi, self.lundi,
                               slot_min=30, now=datetime(2026, 6, 1, 8, 0))
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["date"], "2026-06-22")
        # 10:00,10:30,11:00,11:30 (fin 12:00) → 4 créneaux
        self.assertEqual([c["debut"] for c in slots[0]["creneaux"]], ["10:00", "10:30", "11:00", "11:30"])
        self.assertEqual(slots[0]["creneaux"][0]["fin"], "10:30")

    def test_jour_sans_horaire_absent(self):
        # mercredi (3) n'a pas d'horaire → pas dans le résultat
        merc = date(2026, 6, 24)
        slots = generate_slots(self.horaires, set(), merc, merc, now=datetime(2026, 6, 1, 8, 0))
        self.assertEqual(slots, [])

    def test_fermeture_exceptionnelle_exclut_le_jour(self):
        slots = generate_slots(self.horaires, {self.lundi}, self.lundi, self.lundi,
                               now=datetime(2026, 6, 1, 8, 0))
        self.assertEqual(slots, [])

    def test_creneaux_passes_exclus_aujourdhui(self):
        # "maintenant" = lundi 11:15 → seuls 11:30 reste (10:00/10:30/11:00 passés)
        slots = generate_slots(self.horaires, set(), self.lundi, self.lundi,
                               slot_min=30, now=datetime(2026, 6, 22, 11, 15))
        self.assertEqual([c["debut"] for c in slots[0]["creneaux"]], ["11:30"])

    def test_slot_est_valide(self):
        slots = generate_slots(self.horaires, set(), self.lundi, self.lundi,
                               now=datetime(2026, 6, 1, 8, 0))
        self.assertTrue(slot_est_valide(slots, "2026-06-22", "10:30", "11:00"))
        self.assertFalse(slot_est_valide(slots, "2026-06-22", "09:00", "09:30"))
        self.assertFalse(slot_est_valide(slots, "2026-06-23", "10:30", "11:00"))


if __name__ == "__main__":
    unittest.main()
