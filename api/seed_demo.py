"""
Seed de données de démonstration — bibliothèque municipale de taille moyenne.
~500 notices, ~800 exemplaires, ~200 usagers, ~3000 prêts sur 2024-2026, réservations, amendes.
Usage : docker exec quadrisigb-api python3 seed_demo.py
"""
import random
import string
from datetime import date, datetime, timedelta

import bcrypt

from db import pool

random.seed(42)

# Code d'accès au compte lecteur donné à tous les usagers de démonstration :
# sans lui, aucune des pages du compte lecteur n'est visitable sur un jeu de
# démonstration, ni pour une présentation ni pour un audit outillé.
PIN_DEMO = "1234"

# ── Helpers ──────────────────────────────────────────────────────────────────

def rdate(start, end):
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, max(delta, 1)))

def rphone():
    return f"06 {random.randint(10,99)} {random.randint(10,99)} {random.randint(10,99)} {random.randint(10,99)}"

# ── Données réalistes ────────────────────────────────────────────────────────

PRENOMS_F = ["Marie", "Sophie", "Camille", "Julie", "Léa", "Emma", "Chloé", "Manon", "Laura", "Sarah", "Lucie", "Clara", "Anaïs", "Océane", "Pauline", "Margaux", "Alice", "Mathilde", "Jade", "Inès"]
PRENOMS_M = ["Thomas", "Nicolas", "Julien", "Pierre", "Alexandre", "Antoine", "Maxime", "Lucas", "Hugo", "Théo", "Raphaël", "Louis", "Arthur", "Étienne", "Paul", "Gabriel", "Léo", "Nathan", "Adam", "Mehdi"]
NOMS = ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Richard", "Petit", "Durand", "Leroy", "Moreau", "Simon", "Laurent", "Lefebvre", "Michel", "Garcia", "David", "Bertrand", "Roux", "Vincent", "Fournier", "Morel", "Girard", "André", "Mercier", "Blanc", "Guérin", "Boyer", "Garnier", "Chevalier", "François", "Legrand", "Muller", "Henry", "Rousseau", "Nicolas", "Perrin", "Morin", "Mathieu", "Clément", "Gauthier"]
RUES = ["rue de la Paix", "avenue Victor Hugo", "rue des Lilas", "place de la Mairie", "rue du Moulin", "boulevard Pasteur", "impasse des Roses", "allée des Tilleuls", "chemin du Lac", "rue de la Gare", "avenue de la République", "rue Jean Jaurès", "rue Gambetta", "rue Voltaire", "rue Émile Zola"]
VILLES = [("Villebourg", "99100"), ("Sainte-Aurore", "99110"), ("Mont-Rivage", "99120"), ("Boisnoyer", "99130"), ("Prés-le-Roi", "99140"), ("Chêneval", "99150"), ("Vaudrimont", "99160"), ("Le Tremblay-Haut", "99170")]

TITRES_ROMANS = [
    "Le Petit Prince", "Les Misérables", "L'Étranger", "Madame Bovary", "Le Rouge et le Noir",
    "Germinal", "Les Fleurs du mal", "Du côté de chez Swann", "La Peste", "Le Comte de Monte-Cristo",
    "Voyage au bout de la nuit", "Bel-Ami", "Thérèse Raquin", "Notre-Dame de Paris", "La Chartreuse de Parme",
    "Les Liaisons dangereuses", "Candide", "Le Père Goriot", "Nana", "Les Trois Mousquetaires",
    "Vingt mille lieues sous les mers", "L'Assommoir", "La Modification", "Le Hussard sur le toit",
    "Un barrage contre le Pacifique", "La Promesse de l'aube", "Belle du Seigneur", "La Gloire de mon père",
    "Le Grand Meaulnes", "Le Journal d'Anne Frank", "L'Homme qui rit", "Le Lys dans la vallée",
    "La Condition humaine", "Les Raisins de la colère", "Cent ans de solitude", "Le Vieil Homme et la mer",
    "Crime et Châtiment", "Anna Karénine", "Don Quichotte", "Orgueil et Préjugés",
    "Jane Eyre", "Les Hauts de Hurlevent", "1984", "Le Meilleur des mondes", "Fahrenheit 451",
    "Dune", "Fondation", "Neuromancien", "Le Seigneur des anneaux", "Harry Potter à l'école des sorciers",
]
TITRES_JEUNESSE = [
    "Le Petit Nicolas", "Astérix le Gaulois", "Tintin au Tibet", "Le Club des Cinq", "Chair de poule",
    "Tom-Tom et Nana", "Geronimo Stilton", "Journal d'un dégonflé", "Les Carnets de Cerise",
    "Mortelle Adèle", "L'Étranger du pays des songes", "Le Monde de Narnia", "Matilda", "Charlie et la chocolaterie",
    "Le Bon Gros Géant", "Percy Jackson", "Hunger Games", "Divergente", "La Guerre des clans",
    "Les Légendaires", "Lucky Luke", "Gaston Lagaffe", "Les Schtroumpfs", "Boule et Bill", "Kid Paddle",
]
TITRES_DVD = [
    "Intouchables", "Le Fabuleux Destin d'Amélie Poulain", "Les Choristes", "La Grande Vadrouille",
    "Bienvenue chez les Ch'tis", "Le Dîner de cons", "Astérix Mission Cléopâtre", "Les Visiteurs",
    "Ratatouille", "Le Roi Lion", "Frozen", "Toy Story", "Coco", "Vice-Versa", "Kirikou et la sorcière",
]
AUTEURS = [
    ("Saint-Exupéry", "Antoine de"), ("Hugo", "Victor"), ("Camus", "Albert"), ("Flaubert", "Gustave"),
    ("Stendhal", ""), ("Zola", "Émile"), ("Baudelaire", "Charles"), ("Proust", "Marcel"),
    ("Dumas", "Alexandre"), ("Céline", "Louis-Ferdinand"), ("Maupassant", "Guy de"),
    ("Balzac", "Honoré de"), ("Voltaire", ""), ("Laclos", "Choderlos de"), ("Giono", "Jean"),
    ("Duras", "Marguerite"), ("Gary", "Romain"), ("Cohen", "Albert"), ("Pagnol", "Marcel"),
    ("Alain-Fournier", ""), ("Malraux", "André"), ("Steinbeck", "John"), ("García Márquez", "Gabriel"),
    ("Hemingway", "Ernest"), ("Dostoïevski", "Fiodor"), ("Tolstoï", "Léon"), ("Cervantès", "Miguel de"),
    ("Austen", "Jane"), ("Brontë", "Charlotte"), ("Brontë", "Emily"), ("Orwell", "George"),
    ("Huxley", "Aldous"), ("Bradbury", "Ray"), ("Herbert", "Frank"), ("Asimov", "Isaac"),
    ("Tolkien", "J.R.R."), ("Rowling", "J.K."), ("Goscinny", "René"), ("Hergé", ""),
]
EDITEURS = ["Gallimard", "Flammarion", "Le Seuil", "Actes Sud", "Albin Michel", "Hachette", "Stock", "Grasset", "Pocket", "Folio"]
SECTIONS = ["Adulte", "Jeunesse", "Ado", "Bébé lecteur"]
LOCALISATIONS = ["Rez-de-chaussée", "1er étage", "Espace multimédia", "Salle d'étude", "Réserve"]
COTES_PREFIX = ["R", "RJ", "BD", "DVD", "P", "C", "D"]

# Appariement titre → (nom, prénom) auteur cohérent. Corrige l'ancien
# random.choice(AUTEURS) qui attribuait un auteur au hasard (« Le Petit Prince » par Hemingway).
TITRE_AUTEUR = {
    "Le Petit Prince": ("Saint-Exupéry", "Antoine de"), "Les Misérables": ("Hugo", "Victor"),
    "L'Étranger": ("Camus", "Albert"), "Madame Bovary": ("Flaubert", "Gustave"),
    "Le Rouge et le Noir": ("Stendhal", ""), "Germinal": ("Zola", "Émile"),
    "Les Fleurs du mal": ("Baudelaire", "Charles"), "Du côté de chez Swann": ("Proust", "Marcel"),
    "La Peste": ("Camus", "Albert"), "Le Comte de Monte-Cristo": ("Dumas", "Alexandre"),
    "Voyage au bout de la nuit": ("Céline", "Louis-Ferdinand"), "Bel-Ami": ("Maupassant", "Guy de"),
    "Thérèse Raquin": ("Zola", "Émile"), "Notre-Dame de Paris": ("Hugo", "Victor"),
    "La Chartreuse de Parme": ("Stendhal", ""), "Les Liaisons dangereuses": ("Laclos", "Choderlos de"),
    "Candide": ("Voltaire", ""), "Le Père Goriot": ("Balzac", "Honoré de"), "Nana": ("Zola", "Émile"),
    "Les Trois Mousquetaires": ("Dumas", "Alexandre"), "Vingt mille lieues sous les mers": ("Verne", "Jules"),
    "L'Assommoir": ("Zola", "Émile"), "La Modification": ("Butor", "Michel"),
    "Le Hussard sur le toit": ("Giono", "Jean"), "Un barrage contre le Pacifique": ("Duras", "Marguerite"),
    "La Promesse de l'aube": ("Gary", "Romain"), "Belle du Seigneur": ("Cohen", "Albert"),
    "La Gloire de mon père": ("Pagnol", "Marcel"), "Le Grand Meaulnes": ("Alain-Fournier", ""),
    "Le Journal d'Anne Frank": ("Frank", "Anne"), "L'Homme qui rit": ("Hugo", "Victor"),
    "Le Lys dans la vallée": ("Balzac", "Honoré de"), "La Condition humaine": ("Malraux", "André"),
    "Les Raisins de la colère": ("Steinbeck", "John"), "Cent ans de solitude": ("García Márquez", "Gabriel"),
    "Le Vieil Homme et la mer": ("Hemingway", "Ernest"), "Crime et Châtiment": ("Dostoïevski", "Fiodor"),
    "Anna Karénine": ("Tolstoï", "Léon"), "Don Quichotte": ("Cervantès", "Miguel de"),
    "Orgueil et Préjugés": ("Austen", "Jane"), "Jane Eyre": ("Brontë", "Charlotte"),
    "Les Hauts de Hurlevent": ("Brontë", "Emily"), "1984": ("Orwell", "George"),
    "Le Meilleur des mondes": ("Huxley", "Aldous"), "Fahrenheit 451": ("Bradbury", "Ray"),
    "Dune": ("Herbert", "Frank"), "Fondation": ("Asimov", "Isaac"), "Neuromancien": ("Gibson", "William"),
    "Le Seigneur des anneaux": ("Tolkien", "J.R.R."), "Harry Potter à l'école des sorciers": ("Rowling", "J.K."),
    "Le Petit Nicolas": ("Goscinny", "René"), "Astérix le Gaulois": ("Goscinny", "René"),
    "Tintin au Tibet": ("Hergé", ""), "Le Club des Cinq": ("Blyton", "Enid"), "Chair de poule": ("Stine", "R.L."),
    "Tom-Tom et Nana": ("Reberg", "Évelyne"), "Geronimo Stilton": ("Stilton", "Geronimo"),
    "Journal d'un dégonflé": ("Kinney", "Jeff"), "Les Carnets de Cerise": ("Chamblain", "Joris"),
    "Mortelle Adèle": ("Mr Tan", ""), "Le Monde de Narnia": ("Lewis", "C.S."), "Matilda": ("Dahl", "Roald"),
    "Charlie et la chocolaterie": ("Dahl", "Roald"), "Le Bon Gros Géant": ("Dahl", "Roald"),
    "Percy Jackson": ("Riordan", "Rick"), "Hunger Games": ("Collins", "Suzanne"), "Divergente": ("Roth", "Veronica"),
    "La Guerre des clans": ("Hunter", "Erin"), "Les Légendaires": ("Sobral", "Patrick"), "Lucky Luke": ("Morris", ""),
    "Gaston Lagaffe": ("Franquin", "André"), "Les Schtroumpfs": ("Peyo", ""), "Boule et Bill": ("Roba", "Jean"),
    "Kid Paddle": ("Midam", ""),
    "Intouchables": ("Nakache et Toledano", ""), "Le Fabuleux Destin d'Amélie Poulain": ("Jeunet", "Jean-Pierre"),
    "Les Choristes": ("Barratier", "Christophe"), "La Grande Vadrouille": ("Oury", "Gérard"),
    "Bienvenue chez les Ch'tis": ("Boon", "Dany"), "Le Dîner de cons": ("Veber", "Francis"),
    "Astérix Mission Cléopâtre": ("Chabat", "Alain"), "Les Visiteurs": ("Poiré", "Jean-Marie"),
    "Ratatouille": ("Bird", "Brad"), "Le Roi Lion": ("Allers et Minkoff", ""), "Frozen": ("Buck et Lee", ""),
    "Toy Story": ("Lasseter", "John"), "Coco": ("Unkrich", "Lee"), "Vice-Versa": ("Docter", "Pete"),
    "Kirikou et la sorcière": ("Ocelot", "Michel"),
}


def main():
    conn = pool.get_connection()
    cur = conn.cursor()

    # Vérifier si des données existent déjà
    cur.execute("SELECT COUNT(*) FROM notices")
    if cur.fetchone()[0] > 50:
        print("Des données existent déjà. Abandon.")
        cur.close(); conn.close()
        return

    print("=== Seed de démonstration QuadriSIGB ===")

    # ── Sites ────────────────────────────────────────────────────────────────
    cur.execute("SELECT COUNT(*) FROM sites")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO sites (nom, adresse, code_postal, ville) VALUES (%s,%s,%s,%s)",
                    ("Médiathèque de Villebourg", "12 rue de la République", "99100", "Villebourg"))
        cur.execute("INSERT INTO sites (nom, adresse, code_postal, ville) VALUES (%s,%s,%s,%s)",
                    ("Annexe des Peupliers", "45 avenue des Peupliers", "99100", "Villebourg"))
    conn.commit()
    cur.execute("SELECT id FROM sites ORDER BY id")
    site_ids = [r[0] for r in cur.fetchall()]
    print(f"Sites : {len(site_ids)}")

    # ── Usagers ──────────────────────────────────────────────────────────────
    cur.execute("SELECT id FROM types_abonnement WHERE actif=1 ORDER BY id")
    abo_ids = [r[0] for r in cur.fetchall()]
    if not abo_ids:
        abo_ids = [None]

    usager_ids = []
    pin_hache = bcrypt.hashpw(PIN_DEMO.encode(), bcrypt.gensalt()).decode()
    for i in range(200):
        genre = random.choice(["F", "M"])
        prenom = random.choice(PRENOMS_F if genre == "F" else PRENOMS_M)
        nom = random.choice(NOMS)
        ville, cp = random.choice(VILLES)
        dob = rdate(date(1940, 1, 1), date(2018, 1, 1))
        insc = rdate(date(2022, 1, 1), date(2026, 3, 31))
        abo_id = random.choice(abo_ids)
        site_id = random.choice(site_ids)
        numero = str(100000 + i)
        type_u = "collectivite" if i >= 190 else "individuel"
        raison = f"École {random.choice(['Jules Ferry', 'Jean Moulin', 'Victor Hugo', 'Pasteur', 'Curie'])}" if type_u == "collectivite" else None

        from dateutil.relativedelta import relativedelta
        exp = insc + relativedelta(months=12)

        cur.execute("""
            INSERT INTO usagers (numero, type_usager, nom, prenom, raison_sociale, date_naissance,
                email, telephone, adresse, code_postal, ville, pays,
                type_abonnement_id, date_inscription, date_expiration, site_id, actif, sip2_pin)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'France',%s,%s,%s,%s,1,%s)
        """, (numero, type_u, nom, prenom, raison, dob if type_u == "individuel" else None,
              f"{prenom.lower()}.{nom.lower()}@email.fr" if type_u == "individuel" else f"contact@{raison.lower().replace(' ','-')}.fr" if raison else None,
              rphone(), f"{random.randint(1,99)} {random.choice(RUES)}", cp, ville,
              abo_id, insc, exp, site_id, pin_hache))
        usager_ids.append(cur.lastrowid)
    conn.commit()
    print(f"Usagers : {len(usager_ids)}")

    # ── Notices + Exemplaires ────────────────────────────────────────────────
    notice_ids = []
    exemplaire_ids = []

    all_titles = [(t, "monographie", "Adulte") for t in TITRES_ROMANS] + \
                 [(t, "monographie", "Jeunesse") for t in TITRES_JEUNESSE] + \
                 [(t, "dvd", "Adulte") for t in TITRES_DVD]

    for idx, (titre, type_doc, section) in enumerate(all_titles):
        auteur = TITRE_AUTEUR.get(titre) or random.choice(AUTEURS)
        editeur = random.choice(EDITEURS)
        annee_pub = str(random.randint(1950, 2025))
        isbn = f"978{random.randint(2000000000, 2999999999)}" if type_doc == "monographie" else None

        # Notice
        cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, 'valide')", (type_doc,))
        nid = cur.lastrowid
        notice_ids.append(nid)

        # Zone 200 — Titre
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'200',' ',' ',0)", (nid,))
        zid = cur.lastrowid
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (zid, titre))
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'f',%s,1)", (zid, f"{auteur[1]} {auteur[0]}".strip()))

        # Zone 700 — Auteur
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'700',' ',' ',1)", (nid,))
        zid = cur.lastrowid
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (zid, auteur[0]))
        if auteur[1]:
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'b',%s,1)", (zid, auteur[1]))

        # Zone 010 — ISBN
        if isbn:
            cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'010',' ',' ',2)", (nid,))
            zid = cur.lastrowid
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (zid, isbn))

        # Zone 210 — Éditeur/Date
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'210',' ',' ',3)", (nid,))
        zid = cur.lastrowid
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'c',%s,0)", (zid, editeur))
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'d',%s,1)", (zid, annee_pub))

        # 1 à 3 exemplaires par notice
        nb_ex = random.choices([1, 2, 3], weights=[60, 30, 10])[0]
        for j in range(nb_ex):
            cb = f"CB{100000 + idx * 3 + j}"
            sec = section if section == "Jeunesse" else random.choice(["Adulte", "Adulte", "Ado"])
            loc = random.choice(LOCALISATIONS[:3])
            prefix = "RJ" if sec == "Jeunesse" else ("DVD" if type_doc == "dvd" else "R")
            cote = f"{prefix} {auteur[0][:3].upper()}"
            prix = round(random.uniform(5, 35), 2) if type_doc == "monographie" else round(random.uniform(10, 25), 2)
            date_acq = rdate(date(2020, 1, 1), date(2026, 3, 1))
            site_id = random.choice(site_ids)

            cur.execute("""
                INSERT INTO exemplaires (notice_id, code_barres, cote, section, localisation,
                    type_doc, statut, pret_possible, date_acquisition, prix, site_id)
                VALUES (%s,%s,%s,%s,%s,%s,'disponible',1,%s,%s,%s)
            """, (nid, cb, cote, sec, loc, type_doc, date_acq, prix, site_id))
            exemplaire_ids.append(cur.lastrowid)

    conn.commit()
    print(f"Notices : {len(notice_ids)}, Exemplaires : {len(exemplaire_ids)}")

    # ── Prêts (2024-2026) ────────────────────────────────────────────────────
    pret_count = 0
    for _ in range(3000):
        uid = random.choice(usager_ids)
        eid = random.choice(exemplaire_ids)
        date_pret = rdate(date(2024, 1, 1), date(2026, 3, 31))
        duree = random.choices([14, 21, 28], weights=[20, 60, 20])[0]
        date_retour_prevue = date_pret + timedelta(days=duree)
        retard = random.choices([0, 0, 0, 0, random.randint(1, 15)], weights=[70, 10, 5, 5, 10])[0]

        if date_retour_prevue + timedelta(days=retard) <= date.today():
            date_retour = date_retour_prevue + timedelta(days=retard)
            statut = "rendu"
        elif date_retour_prevue <= date.today():
            date_retour = None
            statut = "en_cours"
        else:
            date_retour = None
            statut = "en_cours"

        site_pret = random.choice(site_ids)
        sur_place = 1 if random.random() < 0.05 else 0

        cur.execute("""
            INSERT INTO prets (exemplaire_id, usager_id, date_pret, date_retour_prevue,
                date_retour_effective, statut, site_pret_id, nb_prolongations)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (eid, uid, date_pret, date_retour_prevue, date_retour, statut, site_pret,
              random.choice([0, 0, 0, 1, 2])))
        pret_count += 1

    conn.commit()
    # Les prêts du jeu de démonstration reçoivent la même caractérisation que
    # ceux de la banque de prêt, faute de quoi les croisements du module
    # décisionnel arriveraient vides sur une base de démonstration.
    from services import pret_caracterisation
    pret_caracterisation.remplir_retroactivement(conn)
    print(f"Prêts : {pret_count}")

    # ── Réservations ─────────────────────────────────────────────────────────
    for _ in range(150):
        uid = random.choice(usager_ids)
        eid = random.choice(exemplaire_ids)
        d = rdate(date(2025, 1, 1), date(2026, 3, 31))
        # statut limité aux valeurs de l'ENUM reservations (plus de 'satisfaite' invalide)
        statut = random.choice(["en_attente", "en_attente", "disponible", "expiree", "annulee"])
        # notice_id et site_id dérivés de l'exemplaire (réservation titre + site de retrait)
        cur.execute("""
            INSERT INTO reservations (notice_id, exemplaire_id, usager_id, site_id, date_resa, statut)
            SELECT e.notice_id, e.id, %s, COALESCE(e.site_id, 1), %s, %s
            FROM exemplaires e WHERE e.id = %s
        """, (uid, d, statut, eid))
    conn.commit()
    print("Réservations : 150")

    # ── Amendes ──────────────────────────────────────────────────────────────
    for _ in range(80):
        uid = random.choice(usager_ids)
        jours = random.randint(1, 20)
        montant = round(jours * 0.10, 2)
        statut = random.choice(["en_cours", "payee", "payee", "dispensee", "annulee"])
        d = rdate(date(2024, 6, 1), date(2026, 3, 31))
        cur.execute("""
            INSERT INTO amendes (usager_id, jours_retard, montant, statut, created_at)
            VALUES (%s,%s,%s,%s,%s)
        """, (uid, jours, montant, statut, d))
    conn.commit()
    print("Amendes : 80")

    # ── Matériel ─────────────────────────────────────────────────────────────
    cur.execute("SELECT id, nom FROM materiel_categories")
    cats = cur.fetchall()
    mat_ids = []
    for cat_id, cat_nom in cats:
        nb = random.randint(3, 8)
        for i in range(nb):
            nom = f"{cat_nom.rstrip('s')} #{i+1}"
            cb = f"MAT{cat_id:02d}{i+1:03d}"
            cur.execute("""
                INSERT INTO materiel_items (categorie_id, nom, code_barres, etat, marque,
                    date_achat, date_fin_garantie, prix, site_id)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (cat_id, nom, cb,
                  random.choices(["fonctionnel", "fonctionnel", "fonctionnel", "en_panne", "en_reparation"], weights=[70, 10, 5, 10, 5])[0],
                  random.choice(["Apple", "Samsung", "Lenovo", "HP", "Logitech", "Sony", "Nintendo", ""]),
                  rdate(date(2022, 1, 1), date(2025, 12, 31)),
                  rdate(date(2025, 1, 1), date(2027, 12, 31)),
                  round(random.uniform(50, 800), 2),
                  random.choice(site_ids)))
            mat_ids.append(cur.lastrowid)
    conn.commit()
    print(f"Matériel : {len(mat_ids)} items")

    # Réservations matériel
    for _ in range(60):
        mid = random.choice(mat_ids)
        d = rdate(date(2025, 6, 1), date(2026, 6, 30))
        duree = random.randint(1, 14)
        statut = random.choice(["reservee", "en_cours", "rendue", "rendue"])
        cur.execute("""
            INSERT INTO materiel_reservations (item_id, reserveur_login, date_debut, date_fin, motif, statut)
            VALUES (%s,'admin',%s,%s,%s,%s)
        """, (mid, d, d + timedelta(days=duree),
              random.choice(["Animation jeunesse", "Atelier numérique", "Classe découverte", "Formation", "Prêt individuel"]),
              statut))
    conn.commit()
    print("Réservations matériel : 60")

    # ── Réindexation Meilisearch ─────────────────────────────────────────────
    try:
        import search_sync
        print("Réindexation Meilisearch en cours...")
        cur.execute("SELECT id, type_doc, statut FROM notices WHERE statut='valide'")
        notices = cur.fetchall()
        for n in notices:
            nid = n[0]
            cur.execute("SELECT id, code, ind1, ind2, position FROM zones WHERE notice_id=%s ORDER BY position", (nid,))
            zrows = cur.fetchall()
            nf = {"id": n[0], "type_doc": n[1], "statut": n[2], "zones": []}
            for zr in zrows:
                cur.execute("SELECT code, valeur, position FROM sous_zones WHERE zone_id=%s ORDER BY position", (zr[0],))
                nf["zones"].append({"id": zr[0], "code": zr[1], "ind1": zr[2], "ind2": zr[3], "position": zr[4], "sous_zones": [{"code": s[0], "valeur": s[1], "position": s[2]} for s in cur.fetchall()]})
            search_sync.index_notice(nf, [])
        print(f"Réindexé {len(notices)} notices.")
    except Exception as e:
        print(f"Réindexation ignorée : {e}")

    cur.close()
    conn.close()
    print("\n=== Seed terminé ===")
    print(f"  {len(notice_ids)} notices, {len(exemplaire_ids)} exemplaires")
    print(f"  {len(usager_ids)} usagers, {pret_count} prêts")
    print(f"  150 réservations, 80 amendes")
    print(f"  {len(mat_ids)} items matériel, 60 réservations matériel")


if __name__ == "__main__":
    main()
