"""
Génération PDF du rapport mensuel.

Utilise fpdf2 pour le layout et matplotlib pour les graphiques (rendus en PNG
puis embeddés). La couleur primaire du client (paramètre `couleur_primaire`
de parametres_globaux) est appliquée pour cohérence avec la personnalisation
graphique du catalogue public.
"""

from __future__ import annotations
import os
from io import BytesIO
from typing import Optional
from fpdf import FPDF

import matplotlib
matplotlib.use("Agg")  # rendu sans serveur d'affichage
import matplotlib.pyplot as plt

from services.rapport_mensuel import RapportMensuel, Ventilation, KPI, SerieMensuelle


# ── Police Unicode embarquée ──────────────────────────────────────────────────
# fpdf2 + Helvetica = latin-1 uniquement, ça crashe sur — … « » et certains
# caractères. On utilise DejaVuSans (Unicode complet) fourni par matplotlib,
# qui est déjà installé dans l'image API. Aucun fichier supplémentaire à
# embarquer dans le repo.
_FONT_DIR = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
FONT_REGULAR = os.path.join(_FONT_DIR, "DejaVuSans.ttf")
FONT_BOLD    = os.path.join(_FONT_DIR, "DejaVuSans-Bold.ttf")
FONT_ITALIC  = os.path.join(_FONT_DIR, "DejaVuSans-Oblique.ttf")
FONT_FAMILY  = "DejaVu"


def _clean(txt) -> str:
    """Avec une police Unicode complète, on a juste besoin de garantir str."""
    return "" if txt is None else str(txt)


# ── Utilitaires couleur ───────────────────────────────────────────────────────

def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    """#RRGGBB -> (R, G, B) en 0-255, fallback sur la couleur par défaut du produit."""
    try:
        s = (hex_str or "").strip().lstrip("#")
        if len(s) == 3:
            s = "".join(c + c for c in s)
        if len(s) != 6:
            raise ValueError
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except Exception:
        return (29, 106, 150)  # #1D6A96 par défaut


def _get_couleur_primaire(conn) -> tuple[int, int, int]:
    cur = conn.cursor()
    cur.execute(
        "SELECT valeur FROM parametres_globaux WHERE cle IN ('couleur_primaire','theme_couleur') "
        "ORDER BY FIELD(cle, 'couleur_primaire','theme_couleur') LIMIT 1"
    )
    row = cur.fetchone()
    cur.close()
    return _hex_to_rgb(row[0] if row else None)


# ── Graphique évolution 12 mois ───────────────────────────────────────────────

def _graphique_12_mois(serie: SerieMensuelle, couleur_rgb: tuple[int, int, int]) -> BytesIO:
    couleur_hex = "#{:02x}{:02x}{:02x}".format(*couleur_rgb)
    fig, ax = plt.subplots(figsize=(10, 4.5))
    x = range(len(serie.mois))
    ax.plot(x, serie.prets, marker="o", linewidth=2, color=couleur_hex, label="Prêts")
    ax.plot(x, serie.retours, marker="s", linewidth=1.5, color="#888", label="Retours", alpha=0.85)
    ax.set_xticks(list(x))
    ax.set_xticklabels(serie.mois, rotation=45, ha="right", fontsize=8)
    ax.grid(axis="y", alpha=0.3, linestyle="--")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    ax.set_ylabel("Volume mensuel", fontsize=9)
    plt.tight_layout()
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


# ── Classe PDF ────────────────────────────────────────────────────────────────

class RapportPDF(FPDF):
    def __init__(self, rapport: RapportMensuel, couleur: tuple[int, int, int]):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.rapport = rapport
        self.couleur = couleur
        self.set_auto_page_break(auto=True, margin=18)
        self.set_title(f"Rapport mensuel {rapport.nom_mois} {rapport.annee} — {rapport.nom_bib}")
        self.set_author("QuadriSIGB")
        self.set_margins(left=15, top=18, right=15)
        # Charger la police DejaVu Unicode (regular, bold, italic)
        self.add_font(FONT_FAMILY, "", FONT_REGULAR)
        self.add_font(FONT_FAMILY, "B", FONT_BOLD)
        self.add_font(FONT_FAMILY, "I", FONT_ITALIC)

    def footer(self):
        self.set_y(-14)
        self.set_font(FONT_FAMILY, "", 8)
        self.set_text_color(140, 140, 140)
        self.cell(0, 5, f"Rapport généré le {self.rapport.date_generation} · Propulsé par QuadriSIGB",
                  align="C")

    def h1(self, txt: str):
        self.set_font(FONT_FAMILY, "B", 22)
        self.set_text_color(*self.couleur)
        self.cell(0, 12, _clean(txt), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(30, 30, 30)

    def h2(self, txt: str):
        # H2 ne doit jamais rester orphelin en bas de page : on garantit au moins
        # 35 mm derrière (titre + ligne accent + début de contenu)
        if self.get_y() + 35 > self.h - self.b_margin:
            self.add_page()
        self.ln(4)
        self.set_font(FONT_FAMILY, "B", 13)
        self.set_text_color(*self.couleur)
        self.cell(0, 8, _clean(txt), new_x="LMARGIN", new_y="NEXT")
        # Ligne accent
        self.set_draw_color(*self.couleur)
        self.set_line_width(0.6)
        y = self.get_y()
        self.line(15, y, 45, y)
        self.ln(4)
        self.set_text_color(30, 30, 30)

    def body_text(self, txt: str):
        self.set_font(FONT_FAMILY, "", 10)
        self.set_text_color(50, 50, 50)
        self.multi_cell(0, 5, _clean(txt))

    def kpi_cards(self, kpis: list[KPI]):
        # Cartes plus hautes pour accueillir jusqu'à 3 années de comparaison
        card_w = 55
        card_h = 42
        gap = 5
        per_row = 3
        rows_total = (len(kpis) + per_row - 1) // per_row
        block_h = rows_total * (card_h + gap)
        # Si le bloc ne tient pas dans l'espace restant, on saute proprement
        if self.get_y() + block_h > self.h - self.b_margin - 4:
            self.add_page()
        x0 = self.l_margin
        y0 = self.get_y()

        for i, k in enumerate(kpis):
            col = i % per_row
            row = i // per_row
            x = x0 + col * (card_w + gap)
            y = y0 + row * (card_h + gap)
            # Carte
            self.set_fill_color(248, 249, 252)
            self.set_draw_color(225, 225, 230)
            self.rect(x, y, card_w, card_h, style="DF")
            # Label
            self.set_xy(x + 3, y + 3)
            self.set_font(FONT_FAMILY, "", 8)
            self.set_text_color(130, 130, 130)
            self.cell(card_w - 6, 4, _clean(k.label.upper()))
            # Valeur
            self.set_xy(x + 3, y + 9)
            self.set_font(FONT_FAMILY, "B", 16)
            self.set_text_color(30, 30, 30)
            self.cell(card_w - 6, 8, f"{k.valeur:,}".replace(",", " "))
            # Historique (jusqu'à 3 années)
            y_hist = y + 19
            self.set_font(FONT_FAMILY, "", 8)
            for (annee, valeur) in k.historique[:3]:
                variation = None
                if valeur and valeur > 0:
                    variation = round(100 * (k.valeur - valeur) / valeur, 1)
                self.set_xy(x + 3, y_hist)
                # Année en gris
                self.set_text_color(130, 130, 130)
                self.cell(14, 4.5, f"{annee}")
                # Valeur absolue
                self.set_text_color(80, 80, 80)
                self.cell(18, 4.5, f"{valeur:,}".replace(",", " "))
                # Variation colorée
                if variation is None:
                    self.set_text_color(160, 160, 160)
                    var_txt = "—"
                elif variation > 0:
                    self.set_text_color(39, 134, 73)
                    var_txt = f"+{variation:.0f}%"
                elif variation < 0:
                    self.set_text_color(192, 57, 43)
                    var_txt = f"{variation:.0f}%"
                else:
                    self.set_text_color(100, 100, 100)
                    var_txt = "0%"
                self.set_font(FONT_FAMILY, "B", 8)
                self.cell(card_w - 6 - 14 - 18, 4.5, var_txt)
                self.set_font(FONT_FAMILY, "", 8)
                y_hist += 5

        self.set_y(y0 + rows_total * (card_h + gap))
        self.set_text_color(30, 30, 30)

    def _ventilation_header(self, v_label: str, mois_courant_annee: int, annees: list[int],
                             col_dim_w: int, col_num_w: int, col_retours_w: int):
        self.set_font(FONT_FAMILY, "B", 8)
        self.set_fill_color(35, 35, 40)
        self.set_text_color(255, 255, 255)
        self.cell(col_dim_w, 7, _clean(v_label), fill=True)
        self.cell(col_num_w, 7, str(mois_courant_annee), align="R", fill=True)
        for a in annees:
            self.cell(col_num_w, 7, str(a), align="R", fill=True)
        self.cell(col_retours_w, 7, "Retours", align="R", fill=True)
        self.ln(7)

    def ventilation_table(self, v: Ventilation, mois_courant_annee: int, limit: int = 12):
        # Colonnes : dimension (wide), mois courant, puis une colonne par année de comparaison, puis retours
        annees = v.annees_comparaison
        col_dim_w = 72
        col_num_w = 20
        col_retours_w = 22
        row_h = 6
        header_h = 7

        # On vérifie qu'on a au moins la place pour l'en-tête + 3 lignes ; sinon on
        # saute à la page suivante (évite un en-tête seul en bas de page).
        if self.get_y() + header_h + 3 * row_h > self.h - self.b_margin - 4:
            self.add_page()

        # En-tête initial
        self._ventilation_header(v.label, mois_courant_annee, annees,
                                  col_dim_w, col_num_w, col_retours_w)

        # Lignes — répétition de l'en-tête si on traverse une page
        self.set_font(FONT_FAMILY, "", 8)
        rows = v.rows[:limit]
        for i, r in enumerate(rows):
            # Si la prochaine ligne déborde, saut + repeat header
            if self.get_y() + row_h > self.h - self.b_margin:
                self.add_page()
                self._ventilation_header(v.label, mois_courant_annee, annees,
                                          col_dim_w, col_num_w, col_retours_w)
                self.set_font(FONT_FAMILY, "", 8)
            bg = (248, 249, 252) if i % 2 == 0 else (255, 255, 255)
            self.set_fill_color(*bg)
            dim = _clean(r["dimension"])
            if len(dim) > 44:
                dim = dim[:42] + "..."
            self.set_text_color(30, 30, 30)
            self.cell(col_dim_w, 6, dim, fill=True)
            # Mois courant en gras
            self.set_font(FONT_FAMILY, "B", 8)
            self.cell(col_num_w, 6, f"{r['prets']:,}".replace(",", " "), align="R", fill=True)
            self.set_font(FONT_FAMILY, "", 8)
            # Chaque année de comparaison
            hist_map = dict(r.get("historique", []))
            for a in annees:
                valeur = hist_map.get(a, 0)
                self.set_text_color(80, 80, 80)
                self.cell(col_num_w, 6, f"{valeur:,}".replace(",", " "), align="R", fill=True)
            self.set_text_color(120, 120, 140)
            self.cell(col_retours_w, 6, f"{r['retours']:,}".replace(",", " "), align="R", fill=True)
            self.set_text_color(30, 30, 30)
            self.ln(6)

        if len(v.rows) > limit:
            self.set_font(FONT_FAMILY, "I", 8)
            self.set_text_color(130, 130, 130)
            self.cell(0, 5, _clean(f"... {len(v.rows) - limit} autre(s) {v.label.lower()}(s) non affichee(s)"),
                      new_x="LMARGIN", new_y="NEXT")
            self.set_text_color(30, 30, 30)

    def chiffre_du_mois(self, cdm: dict):
        block_h = 28
        # Si l'encart ne tient pas dans la page, on saute
        if self.get_y() + block_h > self.h - self.b_margin - 4:
            self.add_page()
        self.set_fill_color(*self.couleur)
        x = self.l_margin
        y = self.get_y()
        w = 210 - 2 * self.l_margin
        self.rect(x, y, w, block_h, style="F")
        self.set_xy(x + 6, y + 4)
        self.set_font(FONT_FAMILY, "B", 9)
        self.set_text_color(255, 255, 255)
        self.cell(0, 5, "CHIFFRE DU MOIS", new_x="LMARGIN", new_y="NEXT")
        self.set_x(x + 6)
        self.set_font(FONT_FAMILY, "B", 14)
        self.cell(0, 8, _clean(cdm["titre"]), new_x="LMARGIN", new_y="NEXT")
        self.set_x(x + 6)
        self.set_font(FONT_FAMILY, "", 9)
        self.multi_cell(w - 12, 4.5, _clean(cdm["commentaire"]))
        self.ln(3)
        self.set_text_color(30, 30, 30)


# ── Point d'entrée ────────────────────────────────────────────────────────────

def rapport_to_pdf_bytes(rapport: RapportMensuel, conn) -> bytes:
    couleur = _get_couleur_primaire(conn)
    pdf = RapportPDF(rapport, couleur)
    pdf.add_page()

    # En-tête de rapport
    pdf.set_font(FONT_FAMILY, "", 10)
    pdf.set_text_color(130, 130, 130)
    pdf.cell(0, 5, _clean(rapport.nom_bib), new_x="LMARGIN", new_y="NEXT")

    pdf.h1(f"Rapport mensuel — {rapport.nom_mois} {rapport.annee}")
    pdf.set_font(FONT_FAMILY, "", 10)
    pdf.set_text_color(90, 90, 90)
    pdf.cell(0, 5,
             "Activité du mois, comparée aux années précédentes. "
             "Évolution sur les 12 derniers mois en fin de rapport.",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # KPIs
    pdf.h2("Chiffres-clés")
    pdf.kpi_cards(rapport.kpis)

    # Chiffre du mois (si détecté)
    if rapport.chiffre_du_mois:
        pdf.ln(6)
        pdf.chiffre_du_mois(rapport.chiffre_du_mois)

    # Ventilations
    for v in rapport.ventilations:
        if not v.rows:
            continue
        pdf.ln(6)
        pdf.h2(f"Ventilation par {_clean(v.label).lower()}")
        pdf.ventilation_table(v, rapport.annee)

    # Évolution 12 mois — on essaie de poser le bloc sur la page courante s'il
    # tient ; sinon on saute. Évite à la fois l'orphelin (h2 seul) et la page
    # presque vide précédant un add_page() forcé.
    if rapport.serie_12m and any(rapport.serie_12m.prets):
        # Estimation : h2 (~15) + image (~95 mm avec ratio matplotlib) + caption (~12) = ~125 mm
        needed_h = 125
        if pdf.get_y() + needed_h > pdf.h - pdf.b_margin - 4:
            pdf.add_page()
        pdf.h2("Évolution sur 12 mois glissants")
        buf = _graphique_12_mois(rapport.serie_12m, couleur)
        pdf.image(buf, x=15, w=180)
        pdf.ln(3)
        pdf.set_font(FONT_FAMILY, "I", 8)
        pdf.set_text_color(130, 130, 130)
        pdf.multi_cell(0, 4,
                       "Volumes bruts par mois, sans désaisonnalisation. "
                       "Les creux estivaux et de fin d'année sont attendus et ne traduisent "
                       "pas forcément une baisse d'activité.")

    out = pdf.output()
    return bytes(out)
