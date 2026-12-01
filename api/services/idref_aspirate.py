"""Aspiration des notices d'autorité depuis IdRef (réservoir national aligné BnF/RAMEAU)
pour les autorités identifiées par un PPN IdRef (issu du $3 des zones 6XX/7XX).

Pour chaque autorité, récupère la notice d'autorité IdRef (forme retenue, formes
rejetées/variantes, ARK BnF, ISNI) et enrichit l'autorité + ses renvois. C'est
l'alignement réel des autorités, par identifiant.

Robuste au débit IdRef : ne cible que les vrais PPN (les identifiants internes Sierra
sont ignorés), respecte le 429/Retry-After avec backoff exponentiel, et reprend là où
elle s'est arrêtée (idempotent : seules les autorités sans idref sont traitées). Conçue
pour tourner par lots / en tâche planifiée à l'échelle d'une reprise de production.
"""
import re
import time
import urllib.request
import urllib.error

from services import file_reindexation

# Un PPN IdRef = 8-9 chiffres + éventuel caractère de contrôle (les identifiants
# internes Sierra, type "1-2000044055", ne sont pas résolvables et sont écartés).
_PPN_RE = r"^[0-9]{8,9}[0-9xX]?$"


class _RateLimited(Exception):
    def __init__(self, retry_after=30):
        self.retry_after = retry_after


def _fetch_idref(ppn):
    try:
        req = urllib.request.Request(f"https://www.idref.fr/{ppn}.rdf",
                                     headers={"User-Agent": "QuadriSIGB-reprise/1.0"})
        xml = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code in (429, 503):                       # débit dépassé : on signale pour backoff
            ra = e.headers.get("Retry-After", "") or ""
            raise _RateLimited(int(ra) if ra.isdigit() else 30)
        return None
    except Exception:
        return None
    pref = re.search(r"<skos:prefLabel[^>]*>([^<]+)</skos:prefLabel>", xml)
    alts = re.findall(r"<skos:altLabel[^>]*>([^<]+)</skos:altLabel>", xml)
    ark = re.search(r"bnf\.fr/ark:/12148/(cb\w+)", xml)
    isni = re.search(r"isni\.org/isni/(\w+)", xml)
    return {
        "pref": pref.group(1).strip() if pref else None,
        "alts": [a.strip() for a in alts],
        "bnf": ark.group(1) if ark else None,
        "isni": isni.group(1) if isni else None,
    }


def aspirate(conn, limit=None, delay=0.5, max_retries=4, max_backoff=300):
    """Enrichit les autorités identifiées par un PPN IdRef. Idempotent et reprenable.
    delay : politesse entre requêtes ; backoff exponentiel sur 429/Retry-After."""
    cur = conn.cursor()
    q = ("SELECT id, bnf_id FROM autorites "
         "WHERE bnf_id IS NOT NULL AND (idref IS NULL OR idref='') "
         f"AND bnf_id REGEXP '{_PPN_RE}'")
    if limit:
        q += f" LIMIT {int(limit)}"
    cur.execute(q)
    rows = cur.fetchall()
    enrichies = renvois = abandons = reindexations = 0
    for aid, ppn in rows:
        d = None
        for attempt in range(max_retries):
            try:
                d = _fetch_idref(ppn)
                break
            except _RateLimited as rl:
                time.sleep(min(rl.retry_after * (2 ** attempt), max_backoff))
        else:
            abandons += 1                              # toujours rate-limité après retries
        time.sleep(delay)
        if not d or not d["pref"]:
            continue
        w = conn.cursor()
        ark = d["bnf"]
        if ark:                                        # bnf_id est UNIQUE
            w.execute("SELECT 1 FROM autorites WHERE bnf_id=%s AND id<>%s LIMIT 1", (ark, aid))
            if w.fetchone():
                ark = None
        w.execute(
            "UPDATE autorites SET forme_retenue=%s, idref=%s, bnf_id=%s, isni=COALESCE(isni,%s) WHERE id=%s",
            (d["pref"], ppn, ark, d["isni"], aid))
        w.execute("DELETE FROM autorite_renvois WHERE autorite_id=%s", (aid,))
        for alt in d["alts"][:25]:
            w.execute("INSERT INTO autorite_renvois (autorite_id, forme) VALUES (%s,%s)", (aid, alt))
            renvois += 1
        w.close()
        conn.commit()
        enrichies += 1
        # La forme retenue vient de changer : les notices reliées portent une
        # vedette périmée dans l'index. La reprise est mise en file plutôt que
        # menée ici, un import du réservoir national touchant parfois des
        # centaines d'autorités d'affilée.
        if file_reindexation.deposer_pour_autorite(conn, aid, libelle=d["pref"]):
            reindexations += 1
    cur.close()
    return {"candidats_ppn": len(rows), "enrichies_depuis_idref": enrichies,
            "renvois_crees": renvois, "abandons_rate_limit": abandons,
            "reindexations_en_file": reindexations}
