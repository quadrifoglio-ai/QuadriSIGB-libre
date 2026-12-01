"""Proxy Matomo API — expose les stats de fréquentation site dans l'UI QuadriSIGB."""
from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional
from db import get_db
from auth import get_current_user
import urllib.request, urllib.parse, json as _json

router = APIRouter(prefix="/api/matomo", tags=["matomo"])


def _get_matomo_cfg(conn):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('matomo_url','matomo_site_id','matomo_token')"
    )
    cfg = {r["cle"]: r["valeur"] for r in cur.fetchall()}
    cur.close()
    return cfg


def _matomo_call(cfg: dict, method: str, extra: dict | None = None) -> dict:
    url = cfg.get("matomo_url", "").rstrip("/")
    token = cfg.get("matomo_token", "")
    site_id = cfg.get("matomo_site_id", "1")
    if not url or not token:
        raise HTTPException(503, "Matomo non configuré")
    params = {
        "module": "API",
        "method": method,
        "idSite": site_id,
        "format": "JSON",
        "token_auth": token,
    }
    if extra:
        params.update(extra)
    data = urllib.parse.urlencode(params).encode()
    try:
        with urllib.request.urlopen(f"{url}/index.php", data=data, timeout=15) as r:
            return _json.loads(r.read())
    except Exception as e:
        raise HTTPException(502, f"Erreur Matomo : {e}")


@router.get("/configured")
def matomo_configured(conn=Depends(get_db), _user=Depends(get_current_user)):
    cfg = _get_matomo_cfg(conn)
    return {"configured": bool(cfg.get("matomo_url") and cfg.get("matomo_token"))}


@router.get("/summary")
def matomo_summary(
    period: str = "day",
    date: str = "today",
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    """Résumé des visites : nb_visits, nb_uniq_visitors, nb_actions, avg_time_on_site, bounce_rate."""
    cfg = _get_matomo_cfg(conn)
    return _matomo_call(cfg, "VisitsSummary.get", {"period": period, "date": date})


@router.get("/visits-over-time")
def matomo_visits_over_time(
    period: str = "day",
    date: str = "last30",
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    """Évolution des visites sur une période."""
    cfg = _get_matomo_cfg(conn)
    return _matomo_call(cfg, "VisitsSummary.getVisits", {"period": period, "date": date})


@router.get("/pages")
def matomo_pages(
    period: str = "month",
    date: str = "today",
    limit: int = 20,
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    """Pages les plus visitées."""
    cfg = _get_matomo_cfg(conn)
    return _matomo_call(cfg, "Actions.getPageUrls", {
        "period": period, "date": date,
        "filter_limit": str(limit), "flat": "1",
    })


@router.get("/referrers")
def matomo_referrers(
    period: str = "month",
    date: str = "today",
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    """Types de sources de trafic."""
    cfg = _get_matomo_cfg(conn)
    return _matomo_call(cfg, "Referrers.getReferrerType", {"period": period, "date": date})


@router.get("/devices")
def matomo_devices(
    period: str = "month",
    date: str = "today",
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    """Répartition par type d'appareil."""
    cfg = _get_matomo_cfg(conn)
    return _matomo_call(cfg, "DevicesDetection.getType", {"period": period, "date": date})


@router.get("/year")
def matomo_year(
    year: int = 2026,
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    """Stats complètes pour une année civile (12 mois)."""
    cfg = _get_matomo_cfg(conn)
    summary = _matomo_call(cfg, "VisitsSummary.get", {
        "period": "range", "date": f"{year}-01-01,{year}-12-31",
    })
    monthly = _matomo_call(cfg, "VisitsSummary.getVisits", {
        "period": "month", "date": f"{year}-01-01,{year}-12-31",
    })
    pages = _matomo_call(cfg, "Actions.getPageUrls", {
        "period": "range", "date": f"{year}-01-01,{year}-12-31",
        "filter_limit": "20", "flat": "1",
    })
    devices = _matomo_call(cfg, "DevicesDetection.getType", {
        "period": "range", "date": f"{year}-01-01,{year}-12-31",
    })
    return {"year": year, "summary": summary, "monthly": monthly, "pages": pages, "devices": devices}


@router.get("/sll")
def matomo_sll(
    year: int = 2026,
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    """Données Matomo pour le rapport SLL — E504 (consultations catalogue)."""
    cfg = _get_matomo_cfg(conn)
    # Pages vues sur /catalogue pour l'année
    pages = _matomo_call(cfg, "Actions.getPageUrls", {
        "period": "range", "date": f"{year}-01-01,{year}-12-31",
        "filter_limit": "100", "flat": "1",
    })
    catalogue_visits = 0
    if isinstance(pages, list):
        for p in pages:
            label = p.get("label", "")
            if "/catalogue" in label:
                catalogue_visits += p.get("nb_visits", 0)
    # Total visites site
    summary = _matomo_call(cfg, "VisitsSummary.get", {
        "period": "range", "date": f"{year}-01-01,{year}-12-31",
    })
    return {
        "year": year,
        "E504": catalogue_visits,
        "E504_label": "Consultations catalogue en ligne",
        "total_visits": summary.get("nb_visits", 0),
        "total_visitors": summary.get("nb_uniq_visitors", 0),
        "total_pageviews": summary.get("nb_actions", 0),
    }


@router.get("/live")
def matomo_live(
    count: int = 10,
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    """Dernières visites en temps réel."""
    cfg = _get_matomo_cfg(conn)
    return _matomo_call(cfg, "Live.getLastVisitsDetails", {
        "filter_limit": str(count), "period": "day", "date": "today",
    })
