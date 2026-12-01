"""Tests de la clé d'œuvre (regroupement par œuvre)."""
from services.work_key import compute_work_key, normalize


def test_normalize_articles_et_accents():
    assert normalize("Le Petit Prince") == normalize("Petit Prince") == "petit prince"
    assert normalize("Saint-Exupéry") == "saint exupery"
    assert normalize("  L'Étranger  ") == "etranger"


def test_memes_editions_meme_cle():
    # Deux éditions de la même œuvre : même forme retenue d'auteur (issue de l'autorité),
    # titre à la casse/espaces près -> même clé.
    k1 = compute_work_key("Saint-Exupéry, Antoine de", None, "Le Petit Prince")
    k2 = compute_work_key("Saint-Exupéry, Antoine de", None, "  le petit  prince ")
    assert k1 is not None and k1 == k2


def test_titre_uniforme_rapproche_les_traductions():
    # Titre uniforme commun -> VF et VO regroupées (même auteur)
    vf = compute_work_key("Tolkien, J.R.R.", "Lord of the Rings", "Le Seigneur des Anneaux")
    vo = compute_work_key("Tolkien, J.R.R.", "Lord of the Rings", "The Lord of the Rings")
    assert vf is not None and vf == vo


def test_oeuvres_differentes_cles_differentes():
    assert compute_work_key("Hugo", None, "Les Misérables") != compute_work_key("Hugo", None, "Notre-Dame de Paris")


def test_prudence_donnees_insuffisantes():
    assert compute_work_key(None, None, "Titre sans auteur") is None
    assert compute_work_key("Auteur sans titre", None, None) is None
    assert compute_work_key("", None, "") is None


if __name__ == "__main__":
    import sys
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn(); print(f"ok  {fn.__name__}")
    print(f"\n{len(fns)} tests OK")
