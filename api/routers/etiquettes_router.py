"""
Router Étiquettes — génération de planches PDF d'étiquettes (codes-barres + cotes)
depuis un panier d'exemplaires.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from typing import List, Optional
from db import get_db
from auth import get_current_user
from fpdf import FPDF
import io

router = APIRouter(prefix="/api/etiquettes", tags=["etiquettes"])

# ── Formats d'étiquettes prédéfinis ─────────────────────────────────────────

FORMATS = {
    "standard": {       # Étiquette classique bibliothèque
        "label": "Standard (38×21 mm — 3 colonnes × 13 lignes)",
        "cols": 3, "rows": 13,
        "lw": 38, "lh": 21,       # largeur / hauteur étiquette (mm)
        "mx": 5, "my": 8,         # marges page
        "gx": 2.5, "gy": 0,       # gouttières
    },
    "dos": {             # Étiquette de dos (petite, cote seule)
        "label": "Étiquette de dos (25×10 mm — 4 colonnes × 27 lignes)",
        "cols": 4, "rows": 27,
        "lw": 25, "lh": 10,
        "mx": 50, "my": 5,
        "gx": 0, "gy": 0,
    },
}


class EtiquettesRequest(BaseModel):
    exemplaire_ids: List[int]
    format: str = "standard"
    contenu: str = "code_barres_cote"   # code_barres_cote | code_barres | cote


@router.post("/pdf")
def generer_etiquettes(data: EtiquettesRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    if data.format not in FORMATS:
        raise HTTPException(400, f"Format inconnu. Formats disponibles : {list(FORMATS.keys())}")

    if not data.exemplaire_ids:
        raise HTTPException(400, "Aucun exemplaire sélectionné")

    # Récupérer les exemplaires
    cur = conn.cursor(dictionary=True)
    placeholders = ",".join(["%s"] * len(data.exemplaire_ids))
    cur.execute(f"""
        SELECT e.id, e.code_barres, e.cote, e.localisation, e.section
        FROM exemplaires e
        WHERE e.id IN ({placeholders})
        ORDER BY e.cote, e.code_barres
    """, data.exemplaire_ids)
    exemplaires = cur.fetchall()
    cur.close()

    if not exemplaires:
        raise HTTPException(404, "Aucun exemplaire trouvé")

    fmt = FORMATS[data.format]
    from services.documents_gestion import lire_modele
    c_modele = conn.cursor()
    modele = lire_modele(c_modele, "etiquette_cote")
    c_modele.close()
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(False)

    col = 0
    row = 0

    for ex in exemplaires:
        if row == 0 and col == 0:
            pdf.add_page()

        x = fmt["mx"] + col * (fmt["lw"] + fmt["gx"])
        y = fmt["my"] + row * (fmt["lh"] + fmt["gy"])

        if data.format == "dos":
            # Étiquette de dos : cote uniquement, centré
            _draw_cote_label(pdf, x, y, fmt["lw"], fmt["lh"], ex.get("cote", ""), modele)
        else:
            # Étiquette standard : code-barres + cote
            _draw_barcode_label(pdf, x, y, fmt["lw"], fmt["lh"], ex, data.contenu)

        col += 1
        if col >= fmt["cols"]:
            col = 0
            row += 1
            if row >= fmt["rows"]:
                row = 0

    buf = io.BytesIO()
    pdf.output(buf)
    buf.seek(0)

    return Response(
        content=buf.read(),
        media_type="application/pdf",
        headers={"Content-Disposition": "inline; filename=etiquettes.pdf"}
    )


@router.post("/pdf/panier/{pid}")
def etiquettes_from_panier(pid: int, format: str = "standard", contenu: str = "code_barres_cote",
                           conn=Depends(get_db), user=Depends(get_current_user)):
    """Générer les étiquettes pour tous les exemplaires d'un panier."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        raise HTTPException(404, "Panier introuvable")
    if p["type_entite"] != "exemplaire":
        raise HTTPException(400, "Ce panier n'est pas un panier d'exemplaires")

    cur.execute("SELECT item_id FROM panier_items WHERE panier_id=%s", (pid,))
    ids = [r["item_id"] for r in cur.fetchall()]
    cur.close()

    if not ids:
        raise HTTPException(400, "Panier vide")

    return generer_etiquettes(
        EtiquettesRequest(exemplaire_ids=ids, format=format, contenu=contenu),
        conn=conn, user=user
    )


@router.get("/formats")
def list_formats(user=Depends(get_current_user)):
    return [{"id": k, "label": v["label"]} for k, v in FORMATS.items()]


# ── Helpers dessin ───────────────────────────────────────────────────────────

def _draw_barcode_label(pdf: FPDF, x: float, y: float, w: float, h: float,
                        ex: dict, contenu: str):
    """Dessine une étiquette standard avec code-barres Code128 et/ou cote."""
    code = ex.get("code_barres", "") or ""
    cote = ex.get("cote", "") or ""

    # Cadre léger (pour découpe)
    pdf.set_draw_color(200, 200, 200)
    pdf.rect(x, y, w, h)

    if contenu in ("code_barres_cote", "code_barres") and code:
        # Code-barres Code128
        try:
            from fpdf.drawing import DeviceRGB
            pdf.set_fill_color(0, 0, 0)
            barcode_y = y + 1.5
            barcode_h = h - 8 if contenu == "code_barres_cote" else h - 5
            pdf.code128(code, x + 2, barcode_y, w=w - 4, h=max(barcode_h, 4))
        except Exception:
            # Fallback texte si code128 non disponible
            pdf.set_font("Helvetica", "", 6)
            pdf.set_xy(x + 1, y + 2)
            pdf.cell(w - 2, 4, code, align="C")

        # Numéro sous le code-barres
        pdf.set_font("Helvetica", "", 5)
        pdf.set_text_color(0, 0, 0)
        if contenu == "code_barres_cote":
            pdf.set_xy(x + 1, y + h - 8)
            pdf.cell(w - 2, 3, code, align="C")

    if contenu in ("code_barres_cote", "cote") and cote:
        pdf.set_font("Helvetica", "B", 7)
        pdf.set_text_color(0, 0, 0)
        pdf.set_xy(x + 1, y + h - 5)
        pdf.cell(w - 2, 4, cote, align="C")


def _draw_cote_label(pdf: FPDF, x: float, y: float, w: float, h: float, cote: str, modele: Optional[dict] = None):
    """Dessine une étiquette de dos (cote seule, gros caractères)."""
    pdf.set_draw_color(200, 200, 200)
    pdf.rect(x, y, w, h)
    from services.acquisitions_suite import _rvb
    # L'étiquette de dos reste petite : la taille réglée s'y applique dans sa limite.
    pdf.set_font((modele or {}).get("police") or "Helvetica", "B", min(int((modele or {}).get("taille") or 8), 10))
    pdf.set_text_color(*_rvb((modele or {}).get("couleur") or "#000000"))
    # Découper la cote en lignes si elle contient des espaces
    parts = cote.split() if cote else [""]
    line_h = min(h / max(len(parts), 1), 4)
    start_y = y + (h - line_h * len(parts)) / 2
    for i, part in enumerate(parts):
        pdf.set_xy(x, start_y + i * line_h)
        pdf.cell(w, line_h, part, align="C")
