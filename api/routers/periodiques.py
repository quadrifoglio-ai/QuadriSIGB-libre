"""
Module Périodiques — abonnements, bulletinage, état de collection (cardex).
"""
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, List
from datetime import date, timedelta
import json
from dateutil.relativedelta import relativedelta
from db import get_db
from auth import get_current_user

router = APIRouter(prefix="/api/periodiques", tags=["periodiques"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class AbonnementIn(BaseModel):
    notice_id: int
    site_id: int = 1
    frequence_id: Optional[int] = None
    pattern_id: Optional[int] = None
    fournisseur: Optional[str] = None
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    grace_jours: int = 7
    cote: Optional[str] = None
    localisation: Optional[str] = None
    nb_exemplaires: int = 1
    note_publique: Optional[str] = None
    note_interne: Optional[str] = None
    val_x: int = 1
    val_y: int = 1
    actif: bool = True
    conservation_duree: Optional[int] = None
    conservation_unite: str = "indefini"  # mois | annees | indefini
    enveloppe_id: Optional[int] = None
    montant_annuel: Optional[float] = None

class NumeroUpdate(BaseModel):
    statut: str
    date_reception: Optional[date] = None
    note: Optional[str] = None
    code_barres: Optional[str] = None  # CB pour création auto de l'exemplaire à la réception

class EtatCollectionUpdate(BaseModel):
    completude: Optional[str] = None
    support: Optional[str] = None
    localisation: Optional[str] = None
    note_publique: Optional[str] = None
    note_interne: Optional[str] = None
    texte_brut_import: Optional[str] = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _calc_label(formule: str, vx: int, vy: Optional[int]) -> str:
    label = formule.replace('{X}', str(vx))
    if vy is not None:
        label = label.replace('{Y}', str(vy))
    return label


def _next_vals(pattern: dict, vx: int, vy: Optional[int], seq: int):
    """Calcule les valeurs X/Y du prochain numéro."""
    nx, ny = vx, vy

    if pattern['var_y_label'] and ny is not None:
        # Y s'incrémente à chaque fois (freq=1) ou tous les N numéros
        freq_y = pattern['var_y_freq'] or 1
        if seq % freq_y == 0:
            ny += pattern['var_y_increment'] or 1
        if pattern['var_y_max'] and ny > pattern['var_y_max']:
            ny = pattern['var_y_val_init'] or 1
            # X s'incrémente quand Y se réinitialise
            nx += pattern['var_x_increment'] or 1
    else:
        # Pas de Y : X s'incrémente chaque fois
        freq_x = pattern['var_x_freq'] or 1
        if seq % freq_x == 0:
            nx += pattern['var_x_increment'] or 1

    if pattern['var_x_max'] and nx > pattern['var_x_max']:
        nx = pattern['var_x_val_init'] or 1

    return nx, ny


def _next_date(date_prevue: date, frequence: dict) -> Optional[date]:
    if not frequence or frequence['nb_unites'] == 0:
        return None
    n = frequence['nb_unites']
    u = frequence['unite']
    if u == 'jour':    return date_prevue + timedelta(days=n)
    if u == 'semaine': return date_prevue + timedelta(weeks=n)
    if u == 'mois':    return date_prevue + relativedelta(months=n)
    if u == 'annee':   return date_prevue + relativedelta(years=n)
    return None


def _get_abo_full(cur, abo_id: int) -> Optional[dict]:
    cur.execute("""
        SELECT a.id, a.notice_id, a.site_id, a.frequence_id, a.pattern_id,
               a.fournisseur, a.date_debut, a.date_fin, a.grace_jours,
               a.cote, a.localisation, a.nb_exemplaires,
               a.note_publique, a.note_interne, a.val_x, a.val_y, a.actif,
               COALESCE(sz.valeur,'[sans titre]') AS titre,
               f.nom AS frequence_nom, f.unite, f.nb_unites,
               p.nom AS pattern_nom, p.formule,
               p.var_x_label, p.var_x_increment, p.var_x_freq, p.var_x_val_init, p.var_x_max,
               p.var_y_label, p.var_y_increment, p.var_y_freq, p.var_y_val_init, p.var_y_max,
               s.nom AS site_nom,
               a.conservation_duree, a.conservation_unite
        FROM periodiques_abonnements a
        LEFT JOIN zones z ON z.notice_id = a.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
        LEFT JOIN periodiques_frequences f ON f.id = a.frequence_id
        LEFT JOIN periodiques_patterns p ON p.id = a.pattern_id
        LEFT JOIN sites s ON s.id = a.site_id
        WHERE a.id = %s
    """, (abo_id,))
    row = cur.fetchone()
    if not row: return None
    cols = ['id','notice_id','site_id','frequence_id','pattern_id',
            'fournisseur','date_debut','date_fin','grace_jours',
            'cote','localisation','nb_exemplaires','note_publique','note_interne',
            'val_x','val_y','actif','titre','frequence_nom','unite','nb_unites',
            'pattern_nom','formule','var_x_label','var_x_increment','var_x_freq',
            'var_x_val_init','var_x_max','var_y_label','var_y_increment','var_y_freq',
            'var_y_val_init','var_y_max','site_nom',
            'conservation_duree','conservation_unite']
    d = dict(zip(cols, row))
    for k in ('date_debut','date_fin'):
        if d[k]: d[k] = str(d[k])
    return d


def _update_retards(cur, conn, abo_id: int, grace: int):
    """Passe attendu → retard si date_prevue + grace < aujourd'hui."""
    seuil = date.today() - timedelta(days=grace)
    cur.execute(
        "UPDATE periodiques_numeros SET statut='retard' "
        "WHERE abonnement_id=%s AND statut='attendu' AND date_prevue < %s",
        (abo_id, seuil)
    )
    conn.commit()


def _recalculer_etat_collection(cur, conn, notice_id: int, site_id: int):
    """Reconstruit l'état de collection depuis les numéros arrivés/lacunes de tous les abonnements."""
    # Récupérer tous les numéros de tous les abonnements pour cette notice × site
    cur.execute("""
        SELECT n.label, n.val_x, n.val_y, n.statut, n.date_reception, n.date_prevue
        FROM periodiques_numeros n
        JOIN periodiques_abonnements a ON a.id = n.abonnement_id
        WHERE a.notice_id = %s AND a.site_id = %s AND n.statut != 'supprime'
        ORDER BY n.date_prevue, n.sequence_no
    """, (notice_id, site_id))
    rows = cur.fetchall()

    if not rows:
        # Pas de numéros → supprimer l'état si existant
        cur.execute(
            "DELETE FROM periodiques_etat_collection WHERE notice_id=%s AND site_id=%s AND auto_genere=1",
            (notice_id, site_id)
        )
        conn.commit()
        return

    arrives = [r for r in rows if r[3] == 'arrive']
    lacunes_list = [r for r in rows if r[3] in ('lacune', 'manquant')]

    nb_recus = len(arrives)
    nb_lacunes = len(lacunes_list)

    # Bornes depuis les arrivés
    annee_debut = annee_fin = None
    numero_debut = numero_fin = None
    volume_debut = volume_fin = None

    if arrives:
        # Années depuis les dates de réception ou prévues
        dates = []
        for r in arrives:
            d = r[4] or r[5]  # date_reception ou date_prevue
            if d:
                dates.append(d.year if hasattr(d, 'year') else int(str(d)[:4]))
        if dates:
            annee_debut = min(dates)
            annee_fin = max(dates)

        # Numéros et volumes depuis val_x / val_y
        val_xs = [r[1] for r in arrives if r[1] is not None]
        val_ys = [r[2] for r in arrives if r[2] is not None]

        # Déterminer si X est le volume ou le numéro via le pattern
        cur.execute("""
            SELECT DISTINCT p.var_x_label, p.var_y_label
            FROM periodiques_abonnements a
            JOIN periodiques_patterns p ON p.id = a.pattern_id
            WHERE a.notice_id = %s AND a.site_id = %s AND a.pattern_id IS NOT NULL
            LIMIT 1
        """, (notice_id, site_id))
        pat = cur.fetchone()
        x_is_volume = pat and pat[0] and 'vol' in pat[0].lower() if pat else False

        if x_is_volume and val_xs:
            volume_debut = str(min(val_xs))
            volume_fin = str(max(val_xs))
            if val_ys:
                numero_debut = str(min(val_ys))
                numero_fin = str(max(val_ys))
        elif val_xs:
            numero_debut = str(min(val_xs))
            numero_fin = str(max(val_xs))

        # Labels premier/dernier pour le résumé
        if not numero_debut:
            numero_debut = arrives[0][0]   # label du premier
            numero_fin = arrives[-1][0]    # label du dernier

    # Lacunes structurées
    lacunes_json = []
    for r in lacunes_list:
        d = r[4] or r[5]
        annee = d.year if d and hasattr(d, 'year') else None
        lacunes_json.append({
            "label": r[0],
            "val_x": r[1],
            "val_y": r[2],
            "annee": annee,
            "statut": r[3],
        })

    # Complétude
    if nb_lacunes == 0 and nb_recus > 0:
        # Vérifier s'il reste des attendus/retards
        nb_en_attente = len([r for r in rows if r[3] in ('attendu', 'retard')])
        completude = 'en_cours' if nb_en_attente > 0 else 'complete'
    elif nb_lacunes > 0:
        completude = 'lacunaire'
    else:
        completude = 'en_cours'

    # Upsert — ne pas écraser les champs manuels (note_publique, note_interne, etc.)
    cur.execute(
        "SELECT id, auto_genere FROM periodiques_etat_collection WHERE notice_id=%s AND site_id=%s",
        (notice_id, site_id)
    )
    existing = cur.fetchone()

    lacunes_str = json.dumps(lacunes_json, ensure_ascii=False) if lacunes_json else None

    if existing:
        cur.execute("""
            UPDATE periodiques_etat_collection SET
                annee_debut=%s, annee_fin=%s,
                volume_debut=%s, volume_fin=%s,
                numero_debut=%s, numero_fin=%s,
                lacunes=%s, nb_recus=%s, nb_lacunes=%s,
                completude=%s
            WHERE id=%s
        """, (annee_debut, annee_fin, volume_debut, volume_fin,
              numero_debut, numero_fin, lacunes_str, nb_recus, nb_lacunes,
              completude, existing[0]))
    else:
        cur.execute("""
            INSERT INTO periodiques_etat_collection
                (notice_id, site_id, annee_debut, annee_fin,
                 volume_debut, volume_fin, numero_debut, numero_fin,
                 lacunes, nb_recus, nb_lacunes, completude, auto_genere)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1)
        """, (notice_id, site_id, annee_debut, annee_fin,
              volume_debut, volume_fin, numero_debut, numero_fin,
              lacunes_str, nb_recus, nb_lacunes, completude))
    conn.commit()


# ── Endpoints fréquences & patterns ──────────────────────────────────────────

@router.get("/frequences")
def list_frequences(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id,nom,unite,nb_unites FROM periodiques_frequences WHERE actif=1 ORDER BY nb_unites")
    rows = cur.fetchall()
    cur.close()
    return [{"id":r[0],"nom":r[1],"unite":r[2],"nb_unites":r[3]} for r in rows]


@router.get("/patterns")
def list_patterns(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("""SELECT id,nom,formule,
        var_x_label,var_x_increment,var_x_freq,var_x_val_init,var_x_max,
        var_y_label,var_y_increment,var_y_freq,var_y_val_init,var_y_max
        FROM periodiques_patterns WHERE actif=1 ORDER BY nom""")
    cols = ['id','nom','formule','var_x_label','var_x_increment','var_x_freq',
            'var_x_val_init','var_x_max','var_y_label','var_y_increment',
            'var_y_freq','var_y_val_init','var_y_max']
    rows = cur.fetchall()
    cur.close()
    return [dict(zip(cols, r)) for r in rows]


# ── Abonnements ───────────────────────────────────────────────────────────────

@router.get("")
def list_abonnements(
    q: str = "", site_id: Optional[int] = None,
    conn=Depends(get_db), _=Depends(get_current_user)
):
    cur = conn.cursor()
    where, params = ["1=1"], []
    if q:
        where.append("(sz.valeur LIKE %s OR a.fournisseur LIKE %s OR a.cote LIKE %s)")
        like = f"%{q}%"; params += [like, like, like]
    if site_id:
        where.append("a.site_id=%s"); params.append(site_id)

    cur.execute(f"""
        SELECT a.id, a.notice_id, a.site_id, a.actif,
               COALESCE(sz.valeur,'[sans titre]') AS titre,
               f.nom AS frequence_nom, a.date_fin, a.cote,
               s.nom AS site_nom, a.fournisseur,
               (SELECT COUNT(*) FROM periodiques_numeros n WHERE n.abonnement_id=a.id) AS nb_numeros,
               (SELECT COUNT(*) FROM periodiques_numeros n WHERE n.abonnement_id=a.id AND n.statut='attendu') AS nb_attendus,
               (SELECT COUNT(*) FROM periodiques_numeros n WHERE n.abonnement_id=a.id AND n.statut='retard') AS nb_retards,
               (SELECT n.label FROM periodiques_numeros n WHERE n.abonnement_id=a.id AND n.statut='arrive'
                ORDER BY n.sequence_no DESC LIMIT 1) AS dernier_recu,
               a.conservation_duree, a.conservation_unite
        FROM periodiques_abonnements a
        LEFT JOIN zones z ON z.notice_id=a.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'
        LEFT JOIN periodiques_frequences f ON f.id=a.frequence_id
        LEFT JOIN sites s ON s.id=a.site_id
        WHERE {' AND '.join(where)}
        ORDER BY titre
    """, params)
    cols = ['id','notice_id','site_id','actif','titre','frequence_nom',
            'date_fin','cote','site_nom','fournisseur','nb_numeros','nb_attendus','nb_retards','dernier_recu',
            'conservation_duree','conservation_unite']
    rows = cur.fetchall()
    cur.close()
    result = [dict(zip(cols, r)) for r in rows]
    for d in result:
        if d['date_fin']: d['date_fin'] = str(d['date_fin'])
    return result


@router.get("/{abo_id:int}")
def get_abonnement(abo_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    abo = _get_abo_full(cur, abo_id)
    if not abo: raise HTTPException(404, "Abonnement introuvable")
    _update_retards(cur, conn, abo_id, abo['grace_jours'] or 7)

    cur.execute("""
        SELECT id, sequence_no, label, val_x, val_y, statut, date_prevue, date_reception, note
        FROM periodiques_numeros WHERE abonnement_id=%s
        ORDER BY sequence_no DESC
    """, (abo_id,))
    cols_n = ['id','sequence_no','label','val_x','val_y','statut','date_prevue','date_reception','note']
    numeros = []
    for r in cur.fetchall():
        d = dict(zip(cols_n, r))
        for k in ('date_prevue','date_reception'):
            if d[k]: d[k] = str(d[k])
        d['exemplaires'] = []
        numeros.append(d)

    # Exemplaires rattachés à chaque fascicule : le bulletinage repris les montre comme
    # ceux reçus à l'écran. La colonne manque sur une base que la reprise n'a pas touchée.
    par_id = {d['id']: d for d in numeros}
    if par_id:
        cur.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                    "AND TABLE_NAME='exemplaires' AND COLUMN_NAME='numero_periodique_id'")
        if cur.fetchone()[0]:
            cur.execute("SELECT e.numero_periodique_id, e.id, e.code_barres, e.statut FROM exemplaires e "
                        "JOIN periodiques_numeros n ON n.id=e.numero_periodique_id WHERE n.abonnement_id=%s", (abo_id,))
            for num_id, ex_id, code_barres, statut in cur.fetchall():
                par_id[num_id]['exemplaires'].append({'id': ex_id, 'code_barres': code_barres, 'statut': statut})

    cur.close()
    abo['numeros'] = numeros
    return abo


@router.post("", status_code=201)
def create_abonnement(body: AbonnementIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO periodiques_abonnements
           (notice_id,site_id,frequence_id,pattern_id,fournisseur,date_debut,date_fin,
            grace_jours,cote,localisation,nb_exemplaires,note_publique,note_interne,
            val_x,val_y,actif,conservation_duree,conservation_unite,enveloppe_id,montant_annuel)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (body.notice_id, body.site_id, body.frequence_id, body.pattern_id,
         body.fournisseur, body.date_debut, body.date_fin, body.grace_jours,
         body.cote, body.localisation, body.nb_exemplaires,
         body.note_publique, body.note_interne, body.val_x, body.val_y, int(body.actif),
         body.conservation_duree, body.conservation_unite, body.enveloppe_id, body.montant_annuel)
    )
    new_id = cur.lastrowid

    # Créer le premier numéro attendu si date_debut fournie
    if body.date_debut and body.pattern_id:
        cur.execute("SELECT formule FROM periodiques_patterns WHERE id=%s", (body.pattern_id,))
        row = cur.fetchone()
        if row:
            label = _calc_label(row[0], body.val_x, body.val_y if body.val_y else None)
            cur.execute(
                "INSERT INTO periodiques_numeros (abonnement_id,sequence_no,label,val_x,val_y,statut,date_prevue) "
                "VALUES (%s,1,%s,%s,%s,'attendu',%s)",
                (new_id, label, body.val_x, body.val_y, body.date_debut)
            )
    conn.commit()
    cur.close()
    return {"id": new_id}


@router.put("/{abo_id}")
def update_abonnement(abo_id: int, body: AbonnementIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM periodiques_abonnements WHERE id=%s", (abo_id,))
    if not cur.fetchone(): raise HTTPException(404, "Abonnement introuvable")
    cur.execute(
        """UPDATE periodiques_abonnements SET
           notice_id=%s,site_id=%s,frequence_id=%s,pattern_id=%s,fournisseur=%s,
           date_debut=%s,date_fin=%s,grace_jours=%s,cote=%s,localisation=%s,
           nb_exemplaires=%s,note_publique=%s,note_interne=%s,actif=%s,
           conservation_duree=%s,conservation_unite=%s,enveloppe_id=%s,montant_annuel=%s
           WHERE id=%s""",
        (body.notice_id, body.site_id, body.frequence_id, body.pattern_id,
         body.fournisseur, body.date_debut, body.date_fin, body.grace_jours,
         body.cote, body.localisation, body.nb_exemplaires,
         body.note_publique, body.note_interne, int(body.actif),
         body.conservation_duree, body.conservation_unite, body.enveloppe_id, body.montant_annuel, abo_id)
    )
    conn.commit()
    cur.close()
    return {"id": abo_id}


# ── Bulletinage ───────────────────────────────────────────────────────────────

@router.post("/{abo_id}/recevoir/{numero_id}")
def recevoir_numero(abo_id: int, numero_id: int, body: NumeroUpdate,
                    conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "SELECT id,sequence_no,val_x,val_y,date_prevue FROM periodiques_numeros "
        "WHERE id=%s AND abonnement_id=%s",
        (numero_id, abo_id)
    )
    num = cur.fetchone()
    if not num: raise HTTPException(404, "Numéro introuvable")
    num_id, seq, vx, vy, date_prevue = num

    reception = body.date_reception or date.today()
    cur.execute(
        "UPDATE periodiques_numeros SET statut=%s, date_reception=%s, note=%s WHERE id=%s",
        (body.statut, reception if body.statut == 'arrive' else None, body.note, num_id)
    )

    # Si arrivé → créer l'exemplaire + générer le numéro suivant
    exemplaire_id = None
    if body.statut == 'arrive':
        abo = _get_abo_full(cur, abo_id)

        # Créer l'exemplaire automatiquement
        if abo:
            # Construire le label du numéro pour la note
            cur.execute("SELECT label FROM periodiques_numeros WHERE id=%s", (num_id,))
            num_label = cur.fetchone()[0] or ""

            cb = body.code_barres.strip() if body.code_barres else None
            if cb:
                # Vérifier unicité du code-barres
                cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s", (cb,))
                if cur.fetchone():
                    raise HTTPException(409, f"Code-barres {cb} déjà utilisé")

            cur.execute(
                """INSERT INTO exemplaires
                   (notice_id, site_id, code_barres, cote, localisation, section,
                    statut, pret_possible, date_acquisition, note)
                   VALUES (%s, %s, %s, %s, %s, %s, 'disponible', 1, %s, %s)""",
                (abo['notice_id'], abo['site_id'], cb,
                 abo['cote'], abo['localisation'], None,
                 reception, f"Réception {num_label}")
            )
            exemplaire_id = cur.lastrowid

        if abo and abo['pattern_id']:
            pattern = {k: abo[k] for k in [
                'var_x_label','var_x_increment','var_x_freq','var_x_val_init','var_x_max',
                'var_y_label','var_y_increment','var_y_freq','var_y_val_init','var_y_max'
            ]}
            nx, ny = _next_vals(pattern, vx, vy if abo['var_y_label'] else None, seq)
            frequence = {'unite': abo['unite'], 'nb_unites': abo['nb_unites']} if abo['unite'] else None
            next_date = _next_date(date_prevue, frequence) if date_prevue else None
            label = _calc_label(abo['formule'], nx, ny)

            # Vérifier qu'il n'existe pas déjà un numéro suivant
            cur.execute(
                "SELECT COUNT(*) FROM periodiques_numeros WHERE abonnement_id=%s AND sequence_no=%s",
                (abo_id, seq + 1)
            )
            if cur.fetchone()[0] == 0:
                cur.execute(
                    "INSERT INTO periodiques_numeros "
                    "(abonnement_id,sequence_no,label,val_x,val_y,statut,date_prevue) "
                    "VALUES (%s,%s,%s,%s,%s,'attendu',%s)",
                    (abo_id, seq + 1, label, nx, ny, next_date)
                )
                # MAJ val_x/val_y courantes sur l'abonnement
                cur.execute(
                    "UPDATE periodiques_abonnements SET val_x=%s, val_y=%s WHERE id=%s",
                    (nx, ny, abo_id)
                )

    conn.commit()

    # Recalculer l'état de collection
    if abo:
        _recalculer_etat_collection(cur, conn, abo['notice_id'], abo['site_id'])

    cur.close()
    return {"ok": True, "exemplaire_id": exemplaire_id, "code_barres": body.code_barres}


@router.patch("/{abo_id}/numeros/{numero_id}")
def patch_numero(abo_id: int, numero_id: int, body: NumeroUpdate,
                 conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE periodiques_numeros SET statut=%s, note=%s WHERE id=%s AND abonnement_id=%s",
        (body.statut, body.note, numero_id, abo_id)
    )
    conn.commit()

    # Recalculer l'état de collection
    abo = _get_abo_full(cur, abo_id)
    if abo:
        _recalculer_etat_collection(cur, conn, abo['notice_id'], abo['site_id'])

    cur.close()
    return {"ok": True}


# ── Gestion manuelle des numéros ─────────────────────────────────────────────

class NumeroManuelIn(BaseModel):
    label: str
    date_prevue: Optional[date] = None
    statut: str = "attendu"
    note: Optional[str] = None


@router.post("/{abo_id}/numeros", status_code=201)
def add_numero_manuel(abo_id: int, body: NumeroManuelIn,
                      conn=Depends(get_db), _=Depends(get_current_user)):
    """Ajouter un numéro manuellement (ex: numéro double 81-82)."""
    cur = conn.cursor()
    cur.execute("SELECT id FROM periodiques_abonnements WHERE id=%s", (abo_id,))
    if not cur.fetchone(): raise HTTPException(404, "Abonnement introuvable")
    # Trouver le prochain sequence_no
    cur.execute("SELECT COALESCE(MAX(sequence_no),0)+1 FROM periodiques_numeros WHERE abonnement_id=%s", (abo_id,))
    next_seq = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO periodiques_numeros (abonnement_id,sequence_no,label,statut,date_prevue,note) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (abo_id, next_seq, body.label, body.statut, body.date_prevue, body.note)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": new_id, "sequence_no": next_seq}


@router.delete("/{abo_id}/numeros/{numero_id}")
def delete_numero(abo_id: int, numero_id: int,
                  conn=Depends(get_db), _=Depends(get_current_user)):
    """Supprimer un numéro du calendrier."""
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM periodiques_numeros WHERE id=%s AND abonnement_id=%s",
        (numero_id, abo_id)
    )
    if cur.rowcount == 0:
        raise HTTPException(404, "Numéro introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@router.put("/{abo_id}/numeros/{numero_id}")
def update_numero(abo_id: int, numero_id: int, body: NumeroManuelIn,
                  conn=Depends(get_db), _=Depends(get_current_user)):
    """Modifier le label/date/statut d'un numéro (ex: renommer 81 → 81-82)."""
    cur = conn.cursor()
    cur.execute(
        "UPDATE periodiques_numeros SET label=%s, date_prevue=%s, statut=%s, note=%s "
        "WHERE id=%s AND abonnement_id=%s",
        (body.label, body.date_prevue, body.statut, body.note, numero_id, abo_id)
    )
    if cur.rowcount == 0:
        raise HTTPException(404, "Numéro introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/{abo_id}/generer")
def generer_numeros(abo_id: int, nb: int = Query(default=52, description="Nombre de numéros à générer"),
                    conn=Depends(get_db), _=Depends(get_current_user)):
    """Pré-générer N numéros à partir du dernier existant."""
    cur = conn.cursor()
    abo = _get_abo_full(cur, abo_id)
    if not abo: raise HTTPException(404, "Abonnement introuvable")
    if not abo['pattern_id']:
        raise HTTPException(400, "Impossible de générer sans pattern de numérotation")

    # Trouver le dernier numéro
    cur.execute(
        "SELECT sequence_no, val_x, val_y, date_prevue FROM periodiques_numeros "
        "WHERE abonnement_id=%s ORDER BY sequence_no DESC LIMIT 1",
        (abo_id,)
    )
    last = cur.fetchone()
    if last:
        seq, vx, vy, dp = last
    else:
        seq, vx, vy, dp = 0, abo['val_x'], abo['val_y'], abo.get('date_debut')
        if isinstance(dp, str): dp = date.fromisoformat(dp)

    pattern = {k: abo[k] for k in [
        'var_x_label','var_x_increment','var_x_freq','var_x_val_init','var_x_max',
        'var_y_label','var_y_increment','var_y_freq','var_y_val_init','var_y_max'
    ]}
    frequence = {'unite': abo['unite'], 'nb_unites': abo['nb_unites']} if abo['unite'] else None

    # Une période de non-parution ne reçoit aucun numéro : le calendrier la saute.
    cur.execute("SELECT date_debut, date_fin FROM periodiques_non_parutions WHERE abonnement_id=%s", (abo_id,))
    non_parutions = cur.fetchall()

    created = 0
    for _ in range(nb):
        nx, ny = _next_vals(pattern, vx, vy if abo['var_y_label'] else None, seq)
        next_dp = _next_date(dp, frequence) if dp and frequence else None
        while next_dp and any(debut <= next_dp <= fin for debut, fin in non_parutions):
            next_dp = _next_date(next_dp, frequence)
        label = _calc_label(abo['formule'], nx, ny)
        seq += 1
        cur.execute(
            "INSERT INTO periodiques_numeros (abonnement_id,sequence_no,label,val_x,val_y,statut,date_prevue) "
            "VALUES (%s,%s,%s,%s,%s,'attendu',%s)",
            (abo_id, seq, label, nx, ny, next_dp)
        )
        vx, vy, dp = nx, ny, next_dp
        created += 1

    # MAJ val_x/val_y sur l'abonnement
    cur.execute("UPDATE periodiques_abonnements SET val_x=%s, val_y=%s WHERE id=%s", (vx, vy, abo_id))
    conn.commit()
    cur.close()
    return {"created": created}


@router.get("/{abo_id}/etat_collection")
def etat_collection(abo_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Résumé de l'état de collection — lacunes, reçus, attendus (ancien endpoint, rétrocompat)."""
    cur = conn.cursor()
    cur.execute("""
        SELECT statut, COUNT(*) as nb, MIN(label) as premier, MAX(label) as dernier
        FROM periodiques_numeros WHERE abonnement_id=%s
        GROUP BY statut ORDER BY FIELD(statut,'arrive','attendu','retard','manquant','lacune')
    """, (abo_id,))
    rows = cur.fetchall()
    cur.execute(
        "SELECT label FROM periodiques_numeros WHERE abonnement_id=%s AND statut='arrive' "
        "ORDER BY sequence_no DESC LIMIT 1", (abo_id,)
    )
    dernier = cur.fetchone()
    cur.close()
    return {
        "par_statut": [{"statut":r[0],"nb":r[1],"premier":r[2],"dernier":r[3]} for r in rows],
        "dernier_recu": dernier[0] if dernier else None,
    }


# ── Cardex / État de collection ──────────────────────────────────────────────

def _format_ec_row(row):
    cols = ['id','notice_id','site_id','annee_debut','annee_fin',
            'volume_debut','volume_fin','numero_debut','numero_fin',
            'lacunes','nb_recus','nb_lacunes','completude','support',
            'localisation','note_publique','note_interne','texte_brut_import',
            'auto_genere','titre','site_nom']
    d = dict(zip(cols, row))
    if d['lacunes'] and isinstance(d['lacunes'], str):
        d['lacunes'] = json.loads(d['lacunes'])
    d['auto_genere'] = bool(d['auto_genere'])
    # Ligne synthétique pour l'affichage
    parts = []
    if d['volume_debut']:
        parts.append(f"Vol. {d['volume_debut']}")
        if d['volume_fin'] and d['volume_fin'] != d['volume_debut']:
            parts[-1] += f" – {d['volume_fin']}"
    if d['numero_debut']:
        parts.append(f"N°{d['numero_debut']}")
        if d['numero_fin'] and d['numero_fin'] != d['numero_debut']:
            parts[-1] += f" – {d['numero_fin']}"
    if d['annee_debut']:
        annees = f"({d['annee_debut']}"
        if d['annee_fin'] and d['annee_fin'] != d['annee_debut']:
            annees += f" – {d['annee_fin']}"
        annees += ")"
        parts.append(annees)
    lac = d.get('lacunes') or []
    if lac:
        lac_labels = [l.get('label','?') for l in lac[:5]]
        lac_str = ", ".join(lac_labels)
        if len(lac) > 5:
            lac_str += f"… (+{len(lac)-5})"
        parts.append(f"[lac. {lac_str}]")
    d['resume'] = " ".join(parts) if parts else "Aucune donnée"
    return d


@router.get("/etat-collection/notice/{notice_id}")
def get_etat_collection_notice(notice_id: int, site_id: Optional[int] = None,
                               conn=Depends(get_db), _=Depends(get_current_user)):
    """État de collection pour une notice (tous sites ou un site spécifique)."""
    cur = conn.cursor()
    where = "ec.notice_id = %s"
    params = [notice_id]
    if site_id:
        where += " AND ec.site_id = %s"
        params.append(site_id)

    cur.execute(f"""
        SELECT ec.id, ec.notice_id, ec.site_id, ec.annee_debut, ec.annee_fin,
               ec.volume_debut, ec.volume_fin, ec.numero_debut, ec.numero_fin,
               ec.lacunes, ec.nb_recus, ec.nb_lacunes, ec.completude, ec.support,
               ec.localisation, ec.note_publique, ec.note_interne, ec.texte_brut_import,
               ec.auto_genere,
               COALESCE(sz.valeur,'[sans titre]') AS titre,
               s.nom AS site_nom
        FROM periodiques_etat_collection ec
        LEFT JOIN zones z ON z.notice_id = ec.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
        LEFT JOIN sites s ON s.id = ec.site_id
        WHERE {where}
        ORDER BY s.nom
    """, params)
    rows = cur.fetchall()
    cur.close()
    return [_format_ec_row(r) for r in rows]


@router.post("/etat-collection/recalculer/{notice_id}")
def recalculer_etat_collection_notice(notice_id: int, site_id: Optional[int] = None,
                                      conn=Depends(get_db), _=Depends(get_current_user)):
    """Recalculer l'état de collection depuis les numéros existants."""
    cur = conn.cursor()
    # Trouver tous les sites concernés
    where = "a.notice_id = %s"
    params = [notice_id]
    if site_id:
        where += " AND a.site_id = %s"
        params.append(site_id)

    cur.execute(f"SELECT DISTINCT a.site_id FROM periodiques_abonnements a WHERE {where}", params)
    sites = [r[0] for r in cur.fetchall()]

    for sid in sites:
        _recalculer_etat_collection(cur, conn, notice_id, sid)

    cur.close()
    return {"recalculated": len(sites), "sites": sites}


@router.put("/etat-collection/{ec_id}")
def update_etat_collection(ec_id: int, body: EtatCollectionUpdate,
                           conn=Depends(get_db), _=Depends(get_current_user)):
    """Modifier manuellement un état de collection (notes, complétude, support…)."""
    cur = conn.cursor()
    cur.execute("SELECT id FROM periodiques_etat_collection WHERE id=%s", (ec_id,))
    if not cur.fetchone():
        raise HTTPException(404, "État de collection introuvable")

    updates, params = [], []
    for field in ('completude','support','localisation','note_publique','note_interne','texte_brut_import'):
        val = getattr(body, field, None)
        if val is not None:
            updates.append(f"{field}=%s")
            params.append(val)

    if updates:
        params.append(ec_id)
        cur.execute(f"UPDATE periodiques_etat_collection SET {','.join(updates)} WHERE id=%s", params)
        conn.commit()

    cur.close()
    return {"ok": True}


@router.post("/{abo_id}/renumeroter")
def renumeroter_numeros(abo_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Recalcule val_x/val_y et labels de tous les numéros selon le pattern actuel."""
    cur = conn.cursor()
    abo = _get_abo_full(cur, abo_id)
    if not abo:
        raise HTTPException(404, "Abonnement introuvable")
    if not abo['pattern_id'] or not abo.get('formule'):
        raise HTTPException(400, "Impossible de renuméroter sans pattern de numérotation")

    pattern = {k: abo[k] for k in [
        'var_x_label','var_x_increment','var_x_freq','var_x_val_init','var_x_max',
        'var_y_label','var_y_increment','var_y_freq','var_y_val_init','var_y_max'
    ]}

    cur.execute(
        "SELECT id FROM periodiques_numeros "
        "WHERE abonnement_id=%s ORDER BY sequence_no ASC",
        (abo_id,)
    )
    rows = cur.fetchall()
    vx, vy = abo['val_x'], abo['val_y']
    updated = 0
    for i, (num_id,) in enumerate(rows):
        if i == 0:
            nx, ny = vx, vy
        else:
            nx, ny = _next_vals(pattern, vx, vy if abo['var_y_label'] else None, i)
        label = _calc_label(abo['formule'], nx, ny if abo['var_y_label'] else None)
        cur.execute(
            "UPDATE periodiques_numeros SET val_x=%s, val_y=%s, label=%s WHERE id=%s",
            (nx, ny, label, num_id)
        )
        vx, vy = nx, ny
        updated += 1

    conn.commit()
    cur.close()
    return {"updated": updated}


# ── Réabonnement en lot ───────────────────────────────────────────────────────

class ReabonnementLotIn(BaseModel):
    abo_ids: List[int]
    duree_mois: int = 12               # durée de reconduction si pas de date explicite
    nouvelle_date_fin: Optional[date] = None
    fournisseur: Optional[str] = None  # changement de fournisseur/marché éventuel
    reactiver: bool = True


@router.get("/echeances", summary="Abonnements arrivant à échéance",
            description="Liste les abonnements actifs dont la date de fin est dépassée ou proche, "
                        "pour préparer le réabonnement en lot.")
def abonnements_echeances(within_days: int = 60, conn=Depends(get_db), _=Depends(get_current_user)):
    seuil = date.today() + timedelta(days=max(0, within_days))
    cur = conn.cursor()
    cur.execute("""
        SELECT a.id, COALESCE(sz.valeur,'[sans titre]') AS titre, a.fournisseur,
               a.date_fin, a.actif, s.nom AS site_nom
        FROM periodiques_abonnements a
        LEFT JOIN zones z ON z.notice_id=a.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'
        LEFT JOIN sites s ON s.id=a.site_id
        WHERE a.date_fin IS NOT NULL AND a.date_fin <= %s
        ORDER BY a.date_fin ASC, titre
    """, (seuil,))
    cols = ['id', 'titre', 'fournisseur', 'date_fin', 'actif', 'site_nom']
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    cur.close()
    for d in rows:
        if d['date_fin']:
            d['date_fin'] = str(d['date_fin'])
    return rows


@router.post("/reabonnement-lot", summary="Réabonner plusieurs abonnements",
             description="Reconduit en une opération une sélection d'abonnements : nouvelle date de fin "
                         "(durée en mois à partir de l'échéance, ou date explicite), réactivation, "
                         "changement de fournisseur facultatif.")
def reabonnement_lot(body: ReabonnementLotIn, conn=Depends(get_db), _=Depends(get_current_user)):
    if not body.abo_ids:
        raise HTTPException(400, "Aucun abonnement sélectionné.")
    cur = conn.cursor()
    details = []
    for aid in body.abo_ids:
        cur.execute("SELECT date_fin FROM periodiques_abonnements WHERE id=%s", (aid,))
        r = cur.fetchone()
        if not r:
            continue
        ancienne_fin = r[0]
        if body.nouvelle_date_fin:
            nouvelle_fin = body.nouvelle_date_fin
        else:
            base = ancienne_fin if (ancienne_fin and ancienne_fin > date.today()) else date.today()
            nouvelle_fin = base + relativedelta(months=body.duree_mois)
        sets = ["date_fin=%s"]
        params = [nouvelle_fin]
        if body.reactiver:
            sets.append("actif=1")
        if body.fournisseur:
            sets.append("fournisseur=%s")
            params.append(body.fournisseur)
        params.append(aid)
        cur.execute(f"UPDATE periodiques_abonnements SET {','.join(sets)} WHERE id=%s", params)
        details.append({"id": aid, "ancienne_date_fin": str(ancienne_fin) if ancienne_fin else None,
                        "nouvelle_date_fin": str(nouvelle_fin)})
    conn.commit()
    cur.close()
    return {"reabonnes": len(details), "details": details}


# ── Courrier de relance fournisseur ───────────────────────────────────────────

class RelanceEnvoiIn(BaseModel):
    fournisseur: str
    site_id: Optional[int] = None
    email: Optional[str] = None     # si fourni, envoi par courriel ; sinon retour du texte (impression)
    message: str = ""


def _retards_par_fournisseur(cur, site_id: Optional[int] = None):
    """Numéros en retard groupés par fournisseur puis par titre."""
    where = ["n.statut='retard'", "a.fournisseur IS NOT NULL", "a.fournisseur<>''"]
    params: list = []
    if site_id:
        where.append("a.site_id=%s")
        params.append(site_id)
    cur.execute(f"""
        SELECT a.fournisseur, a.id AS abo_id,
               COALESCE(sz.valeur,'[sans titre]') AS titre,
               n.id AS numero_id, n.label, n.date_prevue, n.nb_relances, n.reclame_le
        FROM periodiques_numeros n
        JOIN periodiques_abonnements a ON a.id=n.abonnement_id
        LEFT JOIN zones z ON z.notice_id=a.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'
        WHERE {' AND '.join(where)}
        ORDER BY a.fournisseur, titre, n.sequence_no
    """, params)
    out: dict = {}
    for fournisseur, abo_id, titre, numero_id, label, date_prevue, nb_relances, reclame_le in cur.fetchall():
        f = out.setdefault(fournisseur, {"fournisseur": fournisseur, "titres": {}, "numero_ids": []})
        t = f["titres"].setdefault(titre, {"titre": titre, "numeros": []})
        t["numeros"].append({"numero_id": numero_id, "label": label,
                             "date_prevue": str(date_prevue) if date_prevue else None,
                             "nb_relances": nb_relances or 0,
                             "reclame_le": str(reclame_le) if reclame_le else None})
        f["numero_ids"].append(numero_id)
    # Normaliser titres en liste
    result = []
    for f in out.values():
        f["titres"] = list(f["titres"].values())
        f["nb_numeros"] = len(f["numero_ids"])
        result.append(f)
    return result


@router.get("/relances/apercu", summary="Aperçu des relances fournisseur",
            description="Regroupe les numéros en retard par fournisseur (et par titre), avec la liste "
                        "distincte des numéros à réclamer.")
def relances_apercu(site_id: Optional[int] = None, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    res = _retards_par_fournisseur(cur, site_id)
    cur.close()
    return res


def _nom_bib(cur) -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='nom_bibliotheque'")
    r = cur.fetchone()
    return (r[0] if r and r[0] else "La bibliothèque")


def _build_courrier_relance(fournisseur_data: dict, nom_bib: str, message: str) -> str:
    lignes = []
    if message:
        lignes.append(message.strip())
        lignes.append("")
    lignes.append(f"Objet : réclamation de numéros de périodiques non reçus")
    lignes.append("")
    lignes.append(f"Madame, Monsieur,")
    lignes.append("")
    lignes.append("Sauf erreur de notre part, les numéros suivants ne nous sont pas parvenus. "
                  "Nous vous remercions de bien vouloir procéder à leur envoi :")
    lignes.append("")
    for t in fournisseur_data["titres"]:
        nums = ", ".join(n["label"] for n in t["numeros"])
        lignes.append(f"- {t['titre']} : {nums}")
    lignes.append("")
    lignes.append("Avec nos remerciements,")
    lignes.append(nom_bib)
    return "\n".join(lignes)


@router.post("/relances/envoyer", summary="Émettre une relance fournisseur",
             description="Génère le courrier de relance d'un fournisseur (tous titres et numéros en retard "
                         "regroupés). Envoi par courriel si une adresse est fournie, sinon retour du texte "
                         "pour impression. Marque les numéros comme réclamés.")
def relances_envoyer(body: RelanceEnvoiIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    groupes = _retards_par_fournisseur(cur, body.site_id)
    data = next((g for g in groupes if g["fournisseur"] == body.fournisseur), None)
    if not data or not data["numero_ids"]:
        cur.close()
        raise HTTPException(404, "Aucun numéro en retard pour ce fournisseur.")
    nom_bib = _nom_bib(cur)
    texte = _build_courrier_relance(data, nom_bib, body.message)
    envoye = False
    erreur = None
    if body.email:
        import re
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", body.email.strip()):
            cur.close()
            raise HTTPException(400, "Adresse de courriel invalide.")
        from services.notification_service import send_email
        erreur = send_email(body.email.strip(), f"[{nom_bib}] Réclamation de périodiques", texte)
        if erreur:
            cur.close()
            raise HTTPException(502, erreur)
        envoye = True
    # Marquer les numéros comme réclamés (date + compteur)
    ids = data["numero_ids"]
    fmt = ",".join(["%s"] * len(ids))
    cur.execute(f"UPDATE periodiques_numeros SET reclame_le=%s, nb_relances=COALESCE(nb_relances,0)+1 "
                f"WHERE id IN ({fmt})", [date.today()] + ids)
    conn.commit()
    cur.close()
    return {"ok": True, "fournisseur": body.fournisseur, "nb_numeros": len(ids),
            "envoye_par_courriel": envoye, "courrier": texte}


# ── Périodes de non-parution ──────────────────────────────────────────────────

class NonParutionIn(BaseModel):
    date_debut: date
    date_fin: date
    motif: Optional[str] = None


@router.get("/{abo_id}/non-parutions", summary="Périodes sans parution d'un abonnement")
def lister_non_parutions(abo_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, date_debut, date_fin, motif FROM periodiques_non_parutions WHERE abonnement_id=%s ORDER BY date_debut", (abo_id,))
    lignes = [{"id": l[0], "date_debut": str(l[1]), "date_fin": str(l[2]), "motif": l[3]} for l in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/{abo_id}/non-parutions", status_code=201, summary="Déclarer une période de non-parution",
             description="Le calendrier saute cette période ; les numéros attendus qui y tombent sortent des retards.")
def creer_non_parution(abo_id: int, body: NonParutionIn, conn=Depends(get_db), _=Depends(get_current_user)):
    if body.date_fin < body.date_debut:
        raise HTTPException(400, "La fin précède le début")
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM periodiques_abonnements WHERE id=%s", (abo_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Abonnement introuvable")
    cur.execute("INSERT INTO periodiques_non_parutions (abonnement_id, date_debut, date_fin, motif) VALUES (%s,%s,%s,%s)",
                (abo_id, body.date_debut, body.date_fin, body.motif))
    nid = cur.lastrowid
    cur.execute("UPDATE periodiques_numeros SET statut='supprime', note=CONCAT_WS(' ', note, 'Non-parution') "
                "WHERE abonnement_id=%s AND statut IN ('attendu','retard') AND date_prevue BETWEEN %s AND %s",
                (abo_id, body.date_debut, body.date_fin))
    retires = cur.rowcount
    conn.commit(); cur.close()
    return {"id": nid, "numeros_retires": retires}


@router.delete("/{abo_id}/non-parutions/{np_id}", summary="Retirer une période de non-parution")
def supprimer_non_parution(abo_id: int, np_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM periodiques_non_parutions WHERE id=%s AND abonnement_id=%s", (np_id, abo_id))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Dépouillement et couvertures ──────────────────────────────────────────────

class ArticleIn(BaseModel):
    titre: str
    auteur: Optional[str] = None
    pages: Optional[str] = None
    resume: Optional[str] = None
    sujets: List[str] = []


def _numero_de(cur, abo_id: int, numero_id: int):
    cur.execute("SELECT n.label, a.notice_id FROM periodiques_numeros n JOIN periodiques_abonnements a ON a.id=n.abonnement_id "
                "WHERE n.id=%s AND n.abonnement_id=%s", (numero_id, abo_id))
    ligne = cur.fetchone()
    if not ligne:
        raise HTTPException(404, "Numéro introuvable")
    return ligne


def _ajouter_zone(cur, notice_id: int, code: str, position: int, sous_zones: list) -> None:
    cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,' ',' ',%s)", (notice_id, code, position))
    zid = cur.lastrowid
    for rang, (c, v) in enumerate(sous_zones):
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)", (zid, c, v, rang))


@router.get("/{abo_id}/numeros/{numero_id}/articles", summary="Articles dépouillés d'un numéro")
def lister_articles(abo_id: int, numero_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    _numero_de(cur, abo_id, numero_id)
    cur.execute("SELECT a.id, a.notice_id, a.pages, "
                "(SELECT s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id WHERE z.notice_id=a.notice_id AND z.code='200' AND s.code='a' LIMIT 1), "
                "(SELECT s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id WHERE z.notice_id=a.notice_id AND z.code='700' AND s.code='a' LIMIT 1) "
                "FROM periodiques_articles a WHERE a.numero_id=%s ORDER BY a.id", (numero_id,))
    lignes = [{"id": l[0], "notice_id": l[1], "pages": l[2], "titre": l[3], "auteur": l[4]} for l in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/{abo_id}/numeros/{numero_id}/articles", status_code=201, summary="Dépouiller un article",
             description="Crée la notice analytique de l'article, reliée au numéro et au titre du périodique par la zone 461.")
def creer_article(abo_id: int, numero_id: int, body: ArticleIn, conn=Depends(get_db), _=Depends(get_current_user)):
    if not body.titre.strip():
        raise HTTPException(400, "Le titre de l'article est obligatoire")
    cur = conn.cursor()
    label, notice_parent = _numero_de(cur, abo_id, numero_id)
    cur.execute("SELECT s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                "WHERE z.notice_id=%s AND z.code='200' AND s.code='a' LIMIT 1", (notice_parent,))
    titre_parent = (cur.fetchone() or [""])[0]
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('periodique','valide')")
    notice_id = cur.lastrowid
    _ajouter_zone(cur, notice_id, "200", 0, [("a", body.titre.strip())])
    position = 1
    if body.auteur and body.auteur.strip():
        _ajouter_zone(cur, notice_id, "700", position, [("a", body.auteur.strip())]); position += 1
    if body.resume and body.resume.strip():
        _ajouter_zone(cur, notice_id, "330", position, [("a", body.resume.strip())]); position += 1
    for sujet in body.sujets:
        if sujet.strip():
            _ajouter_zone(cur, notice_id, "606", position, [("a", sujet.strip())]); position += 1
    _ajouter_zone(cur, notice_id, "461", position, [("0", str(notice_parent)), ("t", titre_parent), ("v", label or "")])
    cur.execute("INSERT INTO periodiques_articles (numero_id, notice_id, pages) VALUES (%s,%s,%s)", (numero_id, notice_id, body.pages))
    aid = cur.lastrowid
    conn.commit(); cur.close()
    try:
        import search_sync
        from routers.notices import fetch_notice
        from routers.search import get_facets_cfg
        search_sync.index_notice(fetch_notice(conn, notice_id), get_facets_cfg(conn))
    except Exception:
        pass
    return {"id": aid, "notice_id": notice_id}


@router.delete("/{abo_id}/numeros/{numero_id}/articles/{article_id}", summary="Détacher un article du numéro")
def supprimer_article(abo_id: int, numero_id: int, article_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    _numero_de(cur, abo_id, numero_id)
    cur.execute("DELETE FROM periodiques_articles WHERE id=%s AND numero_id=%s", (article_id, numero_id))
    conn.commit(); cur.close()
    return {"ok": True}


@router.post("/{abo_id}/rattacher-articles", summary="Rattacher aux numéros les articles importés",
             description="Relie aux numéros de l'abonnement les notices d'articles dont la zone 461 cite ce titre et ce numéro, "
                         "par exemple après un import de références de presse.")
def rattacher_articles(abo_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT a.notice_id FROM periodiques_abonnements a WHERE a.id=%s", (abo_id,))
    abo = cur.fetchone()
    if not abo:
        cur.close(); raise HTTPException(404, "Abonnement introuvable")
    cur.execute("SELECT s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id WHERE z.notice_id=%s AND z.code='200' AND s.code='a' LIMIT 1", (abo[0],))
    titre = (cur.fetchone() or [""])[0]
    cur.execute("""INSERT INTO periodiques_articles (numero_id, notice_id)
                   SELECT n.id, z.notice_id FROM zones z
                   JOIN sous_zones st ON st.zone_id=z.id AND st.code='t' AND TRIM(st.valeur)=%s
                   JOIN sous_zones sv ON sv.zone_id=z.id AND sv.code='v'
                   JOIN periodiques_numeros n ON n.abonnement_id=%s AND n.label=TRIM(sv.valeur)
                   WHERE z.code='461' AND NOT EXISTS
                     (SELECT 1 FROM periodiques_articles pa WHERE pa.numero_id=n.id AND pa.notice_id=z.notice_id)""", (titre, abo_id))
    nb = cur.rowcount
    conn.commit(); cur.close()
    return {"rattaches": nb}


COUVERTURES = "/app/uploads/couvertures_numeros"


@router.post("/{abo_id}/numeros/{numero_id}/couverture", summary="Déposer la couverture d'un numéro")
async def deposer_couverture(abo_id: int, numero_id: int, fichier: UploadFile = File(...),
                             conn=Depends(get_db), _=Depends(get_current_user)):
    import os
    contenu = await fichier.read()
    if len(contenu) > 5 * 1024 * 1024:
        raise HTTPException(400, "L'image dépasse 5 Mo")
    extension = "png" if contenu[:8] == b"\x89PNG\r\n\x1a\n" else "jpg" if contenu[:3] == b"\xff\xd8\xff" else None
    if not extension:
        raise HTTPException(400, "La couverture doit être une image PNG ou JPEG")
    cur = conn.cursor()
    _numero_de(cur, abo_id, numero_id)
    os.makedirs(COUVERTURES, exist_ok=True)
    nom = f"{numero_id}.{extension}"
    with open(os.path.join(COUVERTURES, nom), "wb") as f:
        f.write(contenu)
    cur.execute("UPDATE periodiques_numeros SET couverture_url=%s WHERE id=%s", (nom, numero_id))
    conn.commit(); cur.close()
    return {"couverture_url": f"/api/periodiques/{abo_id}/numeros/{numero_id}/couverture"}


@router.get("/{abo_id}/numeros/{numero_id}/couverture", summary="Couverture d'un numéro")
def lire_couverture(abo_id: int, numero_id: int, conn=Depends(get_db)):
    import os
    cur = conn.cursor()
    _numero_de(cur, abo_id, numero_id)
    cur.execute("SELECT couverture_url FROM periodiques_numeros WHERE id=%s", (numero_id,))
    nom = (cur.fetchone() or [None])[0]
    cur.close()
    chemin = os.path.join(COUVERTURES, os.path.basename(nom)) if nom else None
    if not chemin or not os.path.isfile(chemin):
        raise HTTPException(404, "Aucune couverture")
    return FileResponse(chemin)
