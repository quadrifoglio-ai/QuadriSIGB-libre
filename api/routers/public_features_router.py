"""Router for public patron features: listes de lecture, avis, RSS, alertes DSI."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional
from db import get_db
from routers.opac import get_current_patron
from auth import get_current_user
from datetime import date, datetime
import os, smtplib
from email.mime.text import MIMEText

router = APIRouter(tags=["public"])

# ── Listes de lecture ────────────────────────────────────────────────────────

class ListeIn(BaseModel):
    nom: str

class ListeItemIn(BaseModel):
    notice_id: int


@router.get("/api/public/listes")
def get_listes(patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT l.id, l.nom, l.created_at, COUNT(li.id) AS nb_items
        FROM usager_listes l
        LEFT JOIN usager_liste_items li ON li.liste_id = l.id
        WHERE l.usager_id = %s
        GROUP BY l.id
        ORDER BY l.created_at DESC
    """, (usager_id,))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r["created_at"]:
            r["created_at"] = str(r["created_at"])
    return rows


@router.post("/api/public/listes")
def create_liste(body: ListeIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    nom = body.nom.strip()
    if not nom:
        raise HTTPException(400, "Le nom de la liste est requis.")
    if len(nom) > 100:
        raise HTTPException(400, "Le nom de la liste ne doit pas dépasser 100 caractères.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS c FROM usager_listes WHERE usager_id = %s", (usager_id,))
    if cur.fetchone()["c"] >= 20:
        cur.close()
        raise HTTPException(400, "Nombre maximum de listes atteint (20).")
    cur.execute("INSERT INTO usager_listes (usager_id, nom) VALUES (%s, %s)", (usager_id, nom))
    conn.commit()
    liste_id = cur.lastrowid
    cur.close()
    return {"id": liste_id, "nom": nom}


@router.delete("/api/public/listes/{liste_id}")
def delete_liste(liste_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor()
    cur.execute("DELETE FROM usager_listes WHERE id = %s AND usager_id = %s", (liste_id, usager_id))
    conn.commit()
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Liste introuvable.")
    cur.close()
    return {"ok": True}


@router.get("/api/public/listes/{liste_id}")
def get_liste_detail(liste_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom, created_at FROM usager_listes WHERE id = %s AND usager_id = %s", (liste_id, usager_id))
    liste = cur.fetchone()
    if not liste:
        cur.close()
        raise HTTPException(404, "Liste introuvable.")
    cur.execute("""
        SELECT li.id, li.notice_id, li.added_at,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre,
               MAX(CASE WHEN z.code='200' AND sz.code='f' THEN sz.valeur END) AS auteur,
               MAX(CASE WHEN z.code='010' AND sz.code='a' THEN sz.valeur END) AS isbn
        FROM usager_liste_items li
        JOIN notices n ON n.id = li.notice_id
        JOIN zones z ON z.notice_id = n.id
        JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE li.liste_id = %s
        GROUP BY li.id
        ORDER BY li.added_at DESC
    """, (liste_id,))
    items = cur.fetchall()
    cur.close()
    for it in items:
        if it["added_at"]:
            it["added_at"] = str(it["added_at"])
    liste["items"] = items
    if liste["created_at"]:
        liste["created_at"] = str(liste["created_at"])
    return liste


@router.post("/api/public/listes/{liste_id}/items")
def add_liste_item(liste_id: int, body: ListeItemIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM usager_listes WHERE id = %s AND usager_id = %s", (liste_id, usager_id))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Liste introuvable.")
    try:
        cur.execute("INSERT INTO usager_liste_items (liste_id, notice_id) VALUES (%s, %s)", (liste_id, body.notice_id))
        conn.commit()
    except Exception:
        cur.close()
        raise HTTPException(400, "Ce document est déjà dans la liste.")
    cur.close()
    return {"ok": True}


@router.get("/api/public/listes/{liste_id}/export")
def export_liste(liste_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    """Export a reading list as CSV."""
    import csv as csv_mod
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom FROM usager_listes WHERE id = %s AND usager_id = %s", (liste_id, usager_id))
    liste = cur.fetchone()
    if not liste:
        cur.close()
        raise HTTPException(404, "Liste introuvable.")
    cur.execute("""
        SELECT MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre,
               MAX(CASE WHEN z.code='200' AND sz.code='f' THEN sz.valeur END) AS auteur,
               MAX(CASE WHEN z.code='010' AND sz.code='a' THEN sz.valeur END) AS isbn,
               MAX(CASE WHEN z.code='210' AND sz.code='c' THEN sz.valeur END) AS editeur,
               MAX(CASE WHEN z.code='210' AND sz.code='d' THEN sz.valeur END) AS date_pub,
               n.type_doc
        FROM usager_liste_items li
        JOIN notices n ON n.id = li.notice_id
        LEFT JOIN zones z ON z.notice_id = n.id
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE li.liste_id = %s
        GROUP BY li.id, n.type_doc
        ORDER BY titre
    """, (liste_id,))
    items = cur.fetchall()
    cur.close()
    import io
    output = io.StringIO()
    output.write('\ufeff')  # BOM for Excel
    writer = csv_mod.writer(output, delimiter=';')
    writer.writerow(['Titre', 'Auteur', 'ISBN', 'Editeur', 'Date', 'Type'])
    for it in items:
        writer.writerow([it.get('titre',''), it.get('auteur',''), it.get('isbn',''),
                         it.get('editeur',''), it.get('date_pub',''), it.get('type_doc','')])
    from fastapi.responses import StreamingResponse
    output.seek(0)
    nom_safe = liste["nom"].replace('"', '').replace(' ', '_')
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="liste_{nom_safe}.csv"'}
    )


@router.delete("/api/public/listes/{liste_id}/items/{notice_id}")
def remove_liste_item(liste_id: int, notice_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM usager_listes WHERE id = %s AND usager_id = %s", (liste_id, usager_id))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Liste introuvable.")
    cur.execute("DELETE FROM usager_liste_items WHERE liste_id = %s AND notice_id = %s", (liste_id, notice_id))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Avis et commentaires ────────────────────────────────────────────────────

class AvisIn(BaseModel):
    note: int
    commentaire: Optional[str] = None


@router.post("/api/public/notices/{notice_id}/avis")
def post_avis(notice_id: int, body: AvisIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    if body.note < 1 or body.note > 5:
        raise HTTPException(400, "La note doit être comprise entre 1 et 5.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM notices WHERE id = %s AND statut = 'valide'", (notice_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Notice introuvable.")
    cur.execute("SELECT id FROM usager_avis WHERE notice_id = %s AND usager_id = %s", (notice_id, usager_id))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, "Vous avez déjà déposé un avis sur ce document.")
    commentaire = (body.commentaire or "").strip()[:2000] or None
    cur.execute(
        "INSERT INTO usager_avis (notice_id, usager_id, note, commentaire) VALUES (%s, %s, %s, %s)",
        (notice_id, usager_id, body.note, commentaire)
    )
    conn.commit()
    cur.close()
    return {"detail": "Merci pour votre avis ! Il sera visible après modération."}


@router.get("/api/public/notices/{notice_id}/avis")
def get_avis(notice_id: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT a.id, a.note, a.commentaire, a.created_at,
               u.prenom
        FROM usager_avis a
        JOIN usagers u ON u.id = a.usager_id
        WHERE a.notice_id = %s AND a.statut = 'approuve'
        ORDER BY a.created_at DESC
    """, (notice_id,))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r["created_at"]:
            r["created_at"] = str(r["created_at"])
    # Compute average
    avg = sum(r["note"] for r in rows) / len(rows) if rows else None
    return {"avis": rows, "moyenne": round(avg, 1) if avg else None, "total": len(rows)}


# ── Staff moderation ─────────────────────────────────────────────────────────

@router.get("/api/avis")
def list_avis_staff(statut: str = "en_attente", user=Depends(get_current_user), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT a.id, a.note, a.commentaire, a.statut, a.created_at,
               u.prenom, u.nom AS usager_nom,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre
        FROM usager_avis a
        JOIN usagers u ON u.id = a.usager_id
        JOIN zones z ON z.notice_id = a.notice_id
        JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE a.statut = %s
        GROUP BY a.id
        ORDER BY a.created_at DESC
        LIMIT 200
    """, (statut,))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r["created_at"]:
            r["created_at"] = str(r["created_at"])
    return rows


class AvisStatutIn(BaseModel):
    statut: str

@router.patch("/api/avis/{avis_id}/statut")
def update_avis_statut(avis_id: int, body: AvisStatutIn, user=Depends(get_current_user), conn=Depends(get_db)):
    if body.statut not in ("approuve", "rejete"):
        raise HTTPException(400, "Statut invalide.")
    cur = conn.cursor()
    cur.execute("UPDATE usager_avis SET statut = %s WHERE id = %s", (body.statut, avis_id))
    conn.commit()
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Avis introuvable.")
    cur.close()
    return {"ok": True}


# ── Fil RSS nouveautés ───────────────────────────────────────────────────────

@router.get("/api/public/rss")
def rss_feed(
    type_doc: Optional[str] = None,
    q: Optional[str] = None,
    sujet: Optional[str] = None,
    auteur: Optional[str] = None,
    conn=Depends(get_db),
):
    """Flux RSS du catalogue public.

    Sans paramètre : fil des nouveautés (30 derniers jours). Avec `q`, `sujet`
    ou `auteur` : flux thématique / sur requête (toute recherche du catalogue
    public peut ainsi être suivie comme un flux RSS).
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = 'nom_bibliotheque'")
    row = cur.fetchone()
    nom_bib = row["valeur"] if row else "Bibliothèque"
    base_url = os.getenv("PUBLIC_BASE_URL", "")

    where = ["n.statut = 'valide'"]
    vals: list = []
    if type_doc:
        where.append("n.type_doc = %s"); vals.append(type_doc)
    if q:
        where.append("""EXISTS (SELECT 1 FROM zones zq JOIN sous_zones szq ON szq.zone_id=zq.id
            WHERE zq.notice_id=n.id AND (
                (zq.code='200' AND szq.code IN ('a','e','f')) OR
                (zq.code='700' AND szq.code='a') OR
                (zq.code IN ('606','610') AND szq.code='a')
            ) AND szq.valeur LIKE %s)""")
        vals.append(f"%{q}%")
    if auteur:
        where.append("""EXISTS (SELECT 1 FROM zones za JOIN sous_zones sza ON sza.zone_id=za.id
            WHERE za.notice_id=n.id AND za.code IN ('200','700','701','702') AND sza.code IN ('a','f') AND sza.valeur LIKE %s)""")
        vals.append(f"%{auteur}%")
    if sujet:
        where.append("""EXISTS (SELECT 1 FROM zones zs JOIN sous_zones szs ON szs.zone_id=zs.id
            WHERE zs.notice_id=n.id AND zs.code IN ('606','610','607') AND szs.code='a' AND szs.valeur LIKE %s)""")
        vals.append(f"%{sujet}%")

    # Sans critère thématique, on borne aux nouveautés ; une recherche s'applique à tout le fonds.
    is_thematique = bool(q or sujet or auteur)
    if not is_thematique:
        where.append("n.created_at >= DATE_SUB(NOW(), INTERVAL 30 DAY)")

    cur.execute(f"""
        SELECT n.id, n.type_doc, n.created_at,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre,
               MAX(CASE WHEN z.code='200' AND sz.code='f' THEN sz.valeur END) AS auteur,
               MAX(CASE WHEN z.code='330' AND sz.code='a' THEN sz.valeur END) AS resume,
               MAX(CASE WHEN z.code='010' AND sz.code='a' THEN sz.valeur END) AS isbn
        FROM notices n
        JOIN zones z ON z.notice_id = n.id
        JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE {" AND ".join(where)}
        GROUP BY n.id
        ORDER BY n.created_at DESC
        LIMIT 50
    """, vals)
    rows = cur.fetchall()
    cur.close()

    # Titre du flux et lien self adaptés à la recherche
    crit = []
    if q: crit.append(q)
    if sujet: crit.append(f"sujet : {sujet}")
    if auteur: crit.append(f"auteur : {auteur}")
    if is_thematique:
        feed_titre = f"Recherche « {', '.join(crit)} » — {nom_bib}"
        feed_desc = f"Documents correspondant à la recherche ({', '.join(crit)}) à {nom_bib}"
    elif type_doc:
        feed_titre = f"Nouveautés ({type_doc}) — {nom_bib}"
        feed_desc = f"Dernières acquisitions ({type_doc}) de {nom_bib}"
    else:
        feed_titre = f"Nouveautés — {nom_bib}"
        feed_desc = f"Dernières acquisitions de {nom_bib}"
    import urllib.parse as _u
    qs = _u.urlencode({k: v for k, v in {"type_doc": type_doc, "q": q, "sujet": sujet, "auteur": auteur}.items() if v})
    self_href = f"{base_url}/api/public/rss" + (f"?{qs}" if qs else "")

    items_xml = []
    for r in rows:
        title = _escape_xml(r["titre"] or "[Sans titre]")
        author = _escape_xml(r["auteur"] or "")
        desc = _escape_xml(r["resume"] or "")
        if author:
            desc = f"{author}. {desc}" if desc else author
        link = f"{base_url}/catalogue/{r['id']}"
        pub_date = r["created_at"].strftime("%a, %d %b %Y %H:%M:%S +0000") if r["created_at"] else ""
        items_xml.append(f"""    <item>
      <title>{title}</title>
      <link>{link}</link>
      <description>{desc}</description>
      <pubDate>{pub_date}</pubDate>
      <guid>{link}</guid>
    </item>""")

    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{_escape_xml(feed_titre)}</title>
    <link>{base_url}/catalogue</link>
    <description>{_escape_xml(feed_desc)}</description>
    <language>fr</language>
    <atom:link href="{_escape_xml(self_href)}" rel="self" type="application/rss+xml" />
{chr(10).join(items_xml)}
  </channel>
</rss>"""

    return Response(content=rss_xml, media_type="application/rss+xml; charset=utf-8")


def _escape_xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


@router.get("/api/public/rss/expositions")
def rss_expositions(conn=Depends(get_db)):
    """Flux RSS des expositions virtuelles publiées."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = 'nom_bibliotheque'")
    row = cur.fetchone()
    nom_bib = row["valeur"] if row else "Bibliothèque"
    base_url = os.getenv("PUBLIC_BASE_URL", "")
    cur.execute("""
        SELECT titre, slug, sous_titre, COALESCE(publie_at, created_at) AS date_pub
        FROM expositions
        WHERE statut = 'publie'
        ORDER BY COALESCE(publie_at, created_at) DESC
        LIMIT 50
    """)
    rows = cur.fetchall()
    cur.close()

    items_xml = []
    for r in rows:
        title = _escape_xml(r["titre"] or "[Sans titre]")
        desc = _escape_xml(r["sous_titre"] or "")
        link = f"{base_url}/expositions/{r['slug']}"
        pub_date = r["date_pub"].strftime("%a, %d %b %Y %H:%M:%S +0000") if r["date_pub"] else ""
        items_xml.append(f"""    <item>
      <title>{title}</title>
      <link>{link}</link>
      <description>{desc}</description>
      <pubDate>{pub_date}</pubDate>
      <guid>{link}</guid>
    </item>""")

    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>Expositions virtuelles — {_escape_xml(nom_bib)}</title>
    <link>{base_url}/expositions</link>
    <description>Expositions virtuelles et dossiers numériques de {_escape_xml(nom_bib)}</description>
    <language>fr</language>
    <atom:link href="{base_url}/api/public/rss/expositions" rel="self" type="application/rss+xml" />
{chr(10).join(items_xml)}
  </channel>
</rss>"""
    return Response(content=rss_xml, media_type="application/rss+xml; charset=utf-8")


# ── Alertes DSI ──────────────────────────────────────────────────────────────

class AlerteIn(BaseModel):
    type: str
    valeur: str


@router.get("/api/public/alertes")
def get_alertes(patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT id, type, valeur, actif, dernier_envoi, created_at
        FROM usager_alertes
        WHERE usager_id = %s
        ORDER BY created_at DESC
    """, (usager_id,))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r["created_at"]:
            r["created_at"] = str(r["created_at"])
        if r["dernier_envoi"]:
            r["dernier_envoi"] = str(r["dernier_envoi"])
    return rows


@router.post("/api/public/alertes")
def create_alerte(body: AlerteIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    if body.type not in ("sujet", "auteur", "type_doc"):
        raise HTTPException(400, "Type d'alerte invalide.")
    valeur = body.valeur.strip()
    if not valeur:
        raise HTTPException(400, "La valeur de l'alerte est requise.")
    if len(valeur) > 200:
        raise HTTPException(400, "La valeur ne doit pas dépasser 200 caractères.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS c FROM usager_alertes WHERE usager_id = %s", (usager_id,))
    if cur.fetchone()["c"] >= 30:
        cur.close()
        raise HTTPException(400, "Nombre maximum d'alertes atteint (30).")
    cur.execute(
        "INSERT INTO usager_alertes (usager_id, type, valeur) VALUES (%s, %s, %s)",
        (usager_id, body.type, valeur)
    )
    conn.commit()
    alerte_id = cur.lastrowid
    cur.close()
    return {"id": alerte_id, "type": body.type, "valeur": valeur}


@router.delete("/api/public/alertes/{alerte_id}")
def delete_alerte(alerte_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor()
    cur.execute("DELETE FROM usager_alertes WHERE id = %s AND usager_id = %s", (alerte_id, usager_id))
    conn.commit()
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Alerte introuvable.")
    cur.close()
    return {"ok": True}


@router.post("/api/alertes/envoyer")
def envoyer_alertes(user=Depends(get_current_user), conn=Depends(get_db)):
    """Staff/cron endpoint: check new notices since last send, match alerts, send emails."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT a.id, a.usager_id, a.type, a.valeur, a.dernier_envoi,
               u.email, u.prenom, u.nom
        FROM usager_alertes a
        JOIN usagers u ON u.id = a.usager_id
        WHERE a.actif = 1 AND u.email IS NOT NULL AND u.email != ''
    """)
    alertes = cur.fetchall()
    if not alertes:
        cur.close()
        return {"envois": 0}

    today = date.today()
    envois = 0

    for alerte in alertes:
        depuis = alerte["dernier_envoi"] or date(2000, 1, 1)
        # Match based on type
        if alerte["type"] == "auteur":
            zone_code, sz_code = "200", "f"
        elif alerte["type"] == "sujet":
            zone_code, sz_code = "606", "a"
        elif alerte["type"] == "type_doc":
            cur.execute("""
                SELECT n.id,
                       MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre
                FROM notices n
                JOIN zones z ON z.notice_id = n.id
                JOIN sous_zones sz ON sz.zone_id = z.id
                WHERE n.statut = 'valide' AND n.type_doc = %s AND n.created_at > %s
                GROUP BY n.id
                ORDER BY n.created_at DESC LIMIT 10
            """, (alerte["valeur"], depuis))
            matches = cur.fetchall()
            if matches:
                _send_alerte_email(alerte, matches)
                cur.execute("UPDATE usager_alertes SET dernier_envoi = %s WHERE id = %s", (today, alerte["id"]))
                conn.commit()
                envois += 1
            continue
        else:
            continue

        cur.execute(f"""
            SELECT DISTINCT n.id,
                   MAX(CASE WHEN z2.code='200' AND sz2.code='a' THEN sz2.valeur END) AS titre
            FROM notices n
            JOIN zones z ON z.notice_id = n.id
            JOIN sous_zones sz ON sz.zone_id = z.id AND z.code = %s AND sz.code = %s
            JOIN zones z2 ON z2.notice_id = n.id
            JOIN sous_zones sz2 ON sz2.zone_id = z2.id
            WHERE n.statut = 'valide'
              AND n.created_at > %s
              AND sz.valeur LIKE %s
            GROUP BY n.id
            ORDER BY n.created_at DESC LIMIT 10
        """, (zone_code, sz_code, depuis, f"%{alerte['valeur']}%"))
        matches = cur.fetchall()
        if matches:
            _send_alerte_email(alerte, matches)
            cur.execute("UPDATE usager_alertes SET dernier_envoi = %s WHERE id = %s", (today, alerte["id"]))
            conn.commit()
            envois += 1

    cur.close()
    return {"envois": envois}


def _send_alerte_email(alerte: dict, notices: list):
    smtp_host = os.getenv("SMTP_HOST", "")
    if not smtp_host:
        return
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    smtp_from = os.getenv("SMTP_FROM", smtp_user)
    nom_bib = os.getenv("NOM_BIBLIOTHEQUE", "la bibliothèque")
    base_url = os.getenv("PUBLIC_BASE_URL", "")

    type_label = {"sujet": "le sujet", "auteur": "l'auteur", "type_doc": "le type de document"}
    titres = "\n".join(f"  - {n['titre'] or '[Sans titre]'} : {base_url}/catalogue/{n['id']}" for n in notices)

    body = f"""Bonjour {alerte['prenom'] or alerte['nom'] or ''},

De nouveaux documents correspondant à votre alerte sur {type_label.get(alerte['type'], '')} "{alerte['valeur']}" sont disponibles :

{titres}

Bonne lecture !
{nom_bib}
"""
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = f"Nouveautés : {alerte['valeur']} — {nom_bib}"
    msg["From"] = smtp_from
    msg["To"] = alerte["email"]
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as s:
            s.ehlo()
            if smtp_port != 465:
                s.starttls()
            if smtp_user:
                s.login(smtp_user, smtp_pass)
            s.sendmail(smtp_from, [alerte["email"]], msg.as_string())
    except Exception as e:
        print(f"[SMTP ALERTE ERROR] {e}")
