"""
Import en masse du référentiel Rameau.

⚠️ Opt-in explicite, jamais automatique, jamais sur la démo. Charge le référentiel
des concepts Rameau (dump RDF de data.bnf.fr, dataset « rameau » — PAS « docrameau »
qui ne contient que des liens documents↔sujets) dans la table `autorites`
(source_agence='Rameau'). Job de fond avec progression, purge possible.
Le fichier est fourni par l'admin (upload) ou via une URL.

Parsing N-Triples en flux (skos:prefLabel → vedette, ARK → identifiant) ;
gère .nt, .nt.gz et .tar.gz (multi-membres). Concepts typés « sujet » (SC).
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from typing import Optional
import os, re, gzip, tarfile, tempfile, threading, urllib.request

from db import get_db, get_db_connection
from auth import require_module_admin

router = APIRouter(prefix="/api/autorites/rameau", tags=["rameau"])

_BATCH = 2000

# Format réel des dumps Rameau data.bnf.fr = RDF (N-Triples). On extrait la vedette
# (skos:prefLabel, repli rdfs:label) et l'identifiant ARK du concept.
_PREF = "http://www.w3.org/2004/02/skos/core#prefLabel"
_RDFS = "http://www.w3.org/2000/01/rdf-schema#label"
_ALT = "http://www.w3.org/2004/02/skos/core#altLabel"
_REL = {  # prédicat SKOS → type de lien sémantique (reco BnF RAMEAU)
    "http://www.w3.org/2004/02/skos/core#broader": "TG",
    "http://www.w3.org/2004/02/skos/core#narrower": "TS",
    "http://www.w3.org/2004/02/skos/core#related": "TA",
}
_NT = re.compile(r'^<([^>]+)>\s+<([^>]+)>\s+(.+?)\s*\.\s*$')
_LIT = re.compile(r'^"((?:[^"\\]|\\.)*)"')


def _literal(o: str):
    m = _LIT.match(o.strip())
    if not m:
        return None
    return m.group(1).replace('\\"', '"').replace('\\\\', '\\').replace('\\n', ' ').strip()


def _ark_id(uri: str) -> str:
    """URI data.bnf.fr → identifiant court (ex. cb11931337w), sinon l'URI."""
    if "ark:/12148/" in uri:
        return uri.split("ark:/12148/", 1)[1].split("#")[0].split("/")[0]
    return uri


def parse_ntriples(lines) -> dict:
    """Itérable de lignes N-Triples → {bnf_id: vedette}. prefLabel prioritaire, rdfs:label en repli. Pur."""
    pref, weak = {}, {}
    for line in lines:
        m = _NT.match(line)
        if not m:
            continue
        s, p, o = m.group(1), m.group(2), m.group(3)
        if p == _PREF or p == _RDFS:
            lab = _literal(o)
            if not lab:
                continue
            bid = _ark_id(s)
            (pref if p == _PREF else weak)[bid] = lab
    for bid, lab in weak.items():
        pref.setdefault(bid, lab)
    return pref


def _open_lines(path: str):
    """Génère les lignes texte d'un .nt, .nt.gz ou .tar.gz (multi-membres)."""
    if path.endswith((".tar.gz", ".tgz")):
        with tarfile.open(path, "r:gz") as tf:
            for member in tf:
                if not member.isfile():
                    continue
                f = tf.extractfile(member)
                if not f:
                    continue
                for raw in f:
                    yield raw.decode("utf-8", "replace")
    elif path.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            yield from f
    else:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            yield from f


def parse_concepts(lines) -> dict:
    """Itérable N-Triples → {ark: {'pref':..., 'alt':[...], 'TG':[arks], 'TS':[arks], 'TA':[arks]}}.
    Capture vedette (prefLabel/rdfs:label), renvois (altLabel) et liens TG/TS/TA. Pur."""
    out = {}
    def rec(ark):
        return out.setdefault(ark, {"pref": None, "weak": None, "alt": [], "TG": [], "TS": [], "TA": []})
    for line in lines:
        m = _NT.match(line)
        if not m:
            continue
        s, p, o = m.group(1), m.group(2), m.group(3)
        if p == _PREF:
            lab = _literal(o)
            if lab:
                rec(_ark_id(s))["pref"] = lab
        elif p == _RDFS:
            lab = _literal(o)
            if lab:
                rec(_ark_id(s))["weak"] = lab
        elif p == _ALT:
            lab = _literal(o)
            if lab:
                rec(_ark_id(s))["alt"].append(lab)
        elif p in _REL:
            if o.startswith("<"):
                rec(_ark_id(s))[_REL[p]].append(_ark_id(o.strip()[1:-1]))
    # vedette finale = prefLabel sinon rdfs:label
    for c in out.values():
        if not c["pref"]:
            c["pref"] = c.pop("weak", None)
        else:
            c.pop("weak", None)
    return out


def _run_import(job_id: int, path: str, supprimer_temp: bool):
    conn = get_db_connection()
    cur = conn.cursor()
    crees = traites = 0
    try:
        # Chargement « propre » : on remplace l'ancien référentiel Rameau importé
        # (les renvois/relations partent en cascade via les clés étrangères).
        cur.execute("DELETE FROM autorites WHERE source_agence='Rameau'")
        conn.commit()

        concepts = parse_concepts(_open_lines(path))
        total = sum(1 for c in concepts.values() if c["pref"])
        cur.execute("UPDATE rameau_import_jobs SET total=%s WHERE id=%s", (total, job_id))
        conn.commit()

        # Passe 1 : insérer les concepts (vedettes)
        batch = []
        for ark, c in concepts.items():
            if not c["pref"]:
                continue
            batch.append((c["pref"], ark))
            if len(batch) >= _BATCH:
                cur.executemany("INSERT INTO autorites (type_autorite,statut,forme_retenue,bnf_id,source_agence) "
                                "VALUES ('SC','validee',%s,%s,'Rameau')", batch)
                crees += cur.rowcount; traites += len(batch); batch = []
                conn.commit()
                cur.execute("UPDATE rameau_import_jobs SET traites=%s, crees=%s WHERE id=%s", (traites, crees, job_id))
                conn.commit()
        if batch:
            cur.executemany("INSERT INTO autorites (type_autorite,statut,forme_retenue,bnf_id,source_agence) "
                            "VALUES ('SC','validee',%s,%s,'Rameau')", batch)
            crees += cur.rowcount; traites += len(batch); conn.commit()

        # Index ark → id (une seule requête)
        cur.execute("SELECT id, bnf_id FROM autorites WHERE source_agence='Rameau'")
        arkmap = {bnf_id: aid for aid, bnf_id in cur.fetchall()}

        # Passe 2 : renvois (altLabel) + relations TG/TS/TA
        renvois, relations = [], []
        for ark, c in concepts.items():
            aid = arkmap.get(ark)
            if not aid:
                continue
            for forme in c["alt"]:
                renvois.append((aid, forme[:500]))
            for typ in ("TG", "TS", "TA"):
                for cible in c[typ]:
                    relations.append((aid, typ, cible, arkmap.get(cible),
                                      (concepts.get(cible, {}).get("pref") or None)))
            if len(renvois) >= _BATCH:
                cur.executemany("INSERT INTO autorite_renvois (autorite_id, forme) VALUES (%s,%s)", renvois); renvois = []; conn.commit()
            if len(relations) >= _BATCH:
                cur.executemany("INSERT INTO autorite_relations (autorite_id,type,cible_ark,cible_autorite_id,cible_label) VALUES (%s,%s,%s,%s,%s)", relations); relations = []; conn.commit()
        if renvois:
            cur.executemany("INSERT INTO autorite_renvois (autorite_id, forme) VALUES (%s,%s)", renvois); conn.commit()
        if relations:
            cur.executemany("INSERT INTO autorite_relations (autorite_id,type,cible_ark,cible_autorite_id,cible_label) VALUES (%s,%s,%s,%s,%s)", relations); conn.commit()

        cur.execute("UPDATE rameau_import_jobs SET statut='termine', total=%s, traites=%s, crees=%s, finished_at=NOW() WHERE id=%s",
                    (total, traites, crees, job_id))
        conn.commit()
    except Exception as e:
        cur.execute("UPDATE rameau_import_jobs SET statut='erreur', erreur=%s, traites=%s, crees=%s, finished_at=NOW() WHERE id=%s",
                    (str(e)[:500], traites, crees, job_id))
        conn.commit()
    finally:
        cur.close(); conn.close()
        if supprimer_temp:
            try:
                os.remove(path)
            except OSError:
                pass


@router.get("/status", summary="État du référentiel Rameau importé")
def status(conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS n FROM autorites WHERE source_agence='Rameau'")
    nb = cur.fetchone()["n"]
    cur.execute("SELECT * FROM rameau_import_jobs ORDER BY id DESC LIMIT 1")
    job = cur.fetchone()
    cur.close()
    if job:
        for k in ("created_at", "finished_at"):
            if job.get(k):
                job[k] = job[k].isoformat()
    return {"nb_en_base": nb, "dernier_job": job}


@router.post("/import", status_code=202, summary="Importer en masse un fichier RAMEAU (ISO 2709)")
async def importer(fichier: Optional[UploadFile] = File(None), url: Optional[str] = Form(None),
                   conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    # Refuser un import déjà en cours
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM rameau_import_jobs WHERE statut='en_cours' LIMIT 1")
    if cur.fetchone():
        cur.close(); raise HTTPException(409, "Un import Rameau est déjà en cours.")
    cur.close()

    # Conserver l'extension d'origine (.tar.gz / .gz / .nt) pour le bon décodage
    orig = (fichier.filename if fichier else url) or ""
    suffix = ".tar.gz" if orig.endswith((".tar.gz", ".tgz")) else ".gz" if orig.endswith(".gz") else ".nt"
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    source = None
    if fichier is not None:
        source = fichier.filename
        with open(path, "wb") as out:
            while chunk := await fichier.read(1024 * 1024):
                out.write(chunk)
    elif url:
        source = url
        try:
            urllib.request.urlretrieve(url, path)
        except Exception as e:
            os.remove(path); raise HTTPException(400, f"Téléchargement impossible : {e}")
    else:
        os.remove(path); raise HTTPException(400, "Fournir un fichier (upload) ou une URL.")

    cur = conn.cursor()
    cur.execute("INSERT INTO rameau_import_jobs (statut, source) VALUES ('en_cours', %s)", (source,))
    conn.commit()
    job_id = cur.lastrowid
    cur.close()
    threading.Thread(target=_run_import, args=(job_id, path, True), daemon=True).start()
    return {"job_id": job_id, "statut": "en_cours"}


@router.post("/purge", summary="Purger le référentiel Rameau importé")
def purge(conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM autorites WHERE source_agence='Rameau'")
    n = cur.rowcount
    conn.commit()
    cur.close()
    return {"supprimes": n}
