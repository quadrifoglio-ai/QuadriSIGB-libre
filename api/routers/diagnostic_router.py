"""
Diagnostic système — endpoint admin pour vérifier l'état de santé du serveur.
"""
import os
import time
import socket
import platform
import shutil
import smtplib
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from auth import require_admin_general
from db import get_db

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

import httpx

router = APIRouter(prefix="/api/admin/diagnostic", tags=["admin-diagnostic"])

_START_TIME = time.time()


def _format_uptime(seconds: float) -> str:
    s = int(seconds)
    jours = s // 86400
    heures = (s % 86400) // 3600
    minutes = (s % 3600) // 60
    parts = []
    if jours:
        parts.append(f"{jours}j")
    if heures:
        parts.append(f"{heures}h")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def _dir_size_mb(path: str) -> float:
    total = 0
    try:
        for dirpath, _, filenames in os.walk(path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                try:
                    total += os.path.getsize(fp)
                except OSError:
                    pass
    except OSError:
        pass
    return round(total / (1024 * 1024), 1)


def _get_system_info() -> dict:
    try:
        if HAS_PSUTIL:
            boot = psutil.boot_time()
            uptime_s = time.time() - boot
        else:
            uptime_s = time.time() - _START_TIME
        return {
            "hostname": platform.node(),
            "uptime": _format_uptime(uptime_s),
            "os": f"{platform.system()} {platform.release()}",
            "python_version": platform.python_version(),
        }
    except Exception as e:
        return {"error": str(e)}


def _get_disk_info() -> dict:
    try:
        usage = shutil.disk_usage("/")
        total_gb = round(usage.total / (1024 ** 3), 1)
        used_gb = round(usage.used / (1024 ** 3), 1)
        free_gb = round(usage.free / (1024 ** 3), 1)
        percent = round((usage.used / usage.total) * 100, 1) if usage.total else 0
        uploads_mb = _dir_size_mb("/app/uploads")
        return {
            "total_gb": total_gb,
            "used_gb": used_gb,
            "free_gb": free_gb,
            "percent_used": percent,
            "uploads_size_mb": uploads_mb,
        }
    except Exception as e:
        return {"error": str(e)}


def _get_memory_info() -> dict:
    try:
        if HAS_PSUTIL:
            mem = psutil.virtual_memory()
            return {
                "total_gb": round(mem.total / (1024 ** 3), 1),
                "used_gb": round(mem.used / (1024 ** 3), 1),
                "available_gb": round(mem.available / (1024 ** 3), 1),
                "percent_used": mem.percent,
            }
        else:
            # Fallback : lire /proc/meminfo
            info = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    parts = line.split()
                    if parts[0] in ("MemTotal:", "MemAvailable:", "MemFree:"):
                        info[parts[0].rstrip(":")] = int(parts[1]) * 1024
            total = info.get("MemTotal", 0)
            available = info.get("MemAvailable", info.get("MemFree", 0))
            used = total - available
            return {
                "total_gb": round(total / (1024 ** 3), 1),
                "used_gb": round(used / (1024 ** 3), 1),
                "available_gb": round(available / (1024 ** 3), 1),
                "percent_used": round((used / total) * 100, 1) if total else 0,
            }
    except Exception as e:
        return {"error": str(e)}


def _get_database_info(conn) -> dict:
    try:
        cur = conn.cursor()

        t0 = time.time()
        cur.execute("SELECT VERSION()")
        version = cur.fetchone()[0]
        response_ms = round((time.time() - t0) * 1000, 1)

        db_name = os.getenv("DB_NAME", "quadrisigb_db")
        cur.execute(
            "SELECT ROUND(SUM(data_length + index_length) / 1024 / 1024, 1) "
            "FROM information_schema.tables WHERE table_schema = %s",
            (db_name,),
        )
        row = cur.fetchone()
        size_mb = float(row[0]) if row and row[0] else 0

        cur.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = %s",
            (db_name,),
        )
        tables_count = cur.fetchone()[0]

        cur.execute(
            "SELECT table_name, table_rows, "
            "ROUND((data_length + index_length) / 1024 / 1024, 1) AS size_mb "
            "FROM information_schema.tables "
            "WHERE table_schema = %s "
            "ORDER BY (data_length + index_length) DESC LIMIT 5",
            (db_name,),
        )
        biggest = [
            {"name": r[0], "rows": r[1] or 0, "size_mb": float(r[2]) if r[2] else 0}
            for r in cur.fetchall()
        ]
        cur.close()

        return {
            "status": "ok",
            "version": version,
            "size_mb": size_mb,
            "tables_count": tables_count,
            "biggest_tables": biggest,
            "response_time_ms": response_ms,
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


def _get_meilisearch_info() -> dict:
    meili_url = os.getenv("MEILI_URL", "http://meilisearch:7700")
    meili_key = os.getenv("MEILI_KEY", "")
    headers = {"Authorization": f"Bearer {meili_key}"} if meili_key else {}
    try:
        t0 = time.time()
        r = httpx.get(f"{meili_url}/version", headers=headers, timeout=5)
        response_ms = round((time.time() - t0) * 1000, 1)
        r.raise_for_status()
        version = r.json().get("pkgVersion", "?")

        r2 = httpx.get(f"{meili_url}/indexes", headers=headers, timeout=5)
        r2.raise_for_status()
        results = r2.json().get("results", r2.json()) if isinstance(r2.json(), dict) else r2.json()
        indexes = []
        for idx in (results if isinstance(results, list) else []):
            uid = idx.get("uid", "?")
            # Get stats for this index
            try:
                r3 = httpx.get(f"{meili_url}/indexes/{uid}/stats", headers=headers, timeout=5)
                r3.raise_for_status()
                stats = r3.json()
                indexes.append({
                    "name": uid,
                    "documents": stats.get("numberOfDocuments", 0),
                    "size_mb": round(stats.get("databaseSize", 0) / (1024 * 1024), 1),
                })
            except Exception:
                indexes.append({"name": uid, "documents": 0, "size_mb": 0})

        return {
            "status": "ok",
            "version": version,
            "indexes": indexes,
            "response_time_ms": response_ms,
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


def _get_api_info() -> dict:
    try:
        uptime_s = time.time() - _START_TIME
        t0 = time.time()
        r = httpx.get("http://127.0.0.1:8000/api/health", timeout=5)
        response_ms = round((time.time() - t0) * 1000, 1)
        return {
            "version": "1.0.0",
            "uptime": _format_uptime(uptime_s),
            "response_time_ms": response_ms,
        }
    except Exception as e:
        return {
            "version": "1.0.0",
            "uptime": _format_uptime(time.time() - _START_TIME),
            "response_time_ms": -1,
            "error": str(e),
        }


def _get_sip2_info() -> dict:
    try:
        t0 = time.time()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        result = sock.connect_ex(("sip2", 6001))
        response_ms = round((time.time() - t0) * 1000, 1)
        sock.close()
        if result == 0:
            return {"status": "ok", "response_time_ms": response_ms}
        else:
            return {"status": "error", "error": f"Connection refused (code {result})", "response_time_ms": response_ms}
    except Exception as e:
        return {"status": "error", "error": str(e)}


def _get_smtp_info() -> dict:
    host = os.getenv("SMTP_HOST", "")
    port = int(os.getenv("SMTP_PORT", "587"))
    if not host:
        return {"status": "non configure", "host": ""}
    try:
        t0 = time.time()
        smtp = smtplib.SMTP(host, port, timeout=10)
        smtp.ehlo()
        response_ms = round((time.time() - t0) * 1000, 1)
        smtp.quit()
        return {"status": "ok", "host": host, "response_time_ms": response_ms}
    except Exception as e:
        return {"status": "error", "host": host, "error": str(e)}


@router.get("")
def get_diagnostic(user=Depends(require_admin_general), conn=Depends(get_db)):
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "system": _get_system_info(),
        "disk": _get_disk_info(),
        "memory": _get_memory_info(),
        "database": _get_database_info(conn),
        "meilisearch": _get_meilisearch_info(),
        "api": _get_api_info(),
        "sip2": _get_sip2_info(),
        "smtp": _get_smtp_info(),
    }


# --- Actions de premier niveau ---

# Le redémarrage des services et de la machine passait par la socket du démon de
# conteneurs, montée dans ce conteneur. Une exécution de code obtenue ici donnait
# alors la main sur l'hôte : la commande de redémarrage de la machine créait
# elle-même un conteneur privilégié partageant les processus de l'hôte. Ces deux
# commandes ont été retirées, et la socket avec elles. Le relevé d'état ci-dessus
# reste servi ; l'exploitation des services relève de l'hébergeur.

@router.post("/reindex")
def reindex_meilisearch(user=Depends(require_admin_general)):
    """Force la réindexation complète des notices dans Meilisearch."""
    meili_url = os.getenv("MEILI_URL", "http://meilisearch:7700")
    meili_key = os.getenv("MEILI_KEY", "")
    headers = {"Authorization": f"Bearer {meili_key}"} if meili_key else {}
    try:
        # Supprimer l'index notices
        r = httpx.delete(f"{meili_url}/indexes/notices", headers=headers, timeout=10)
        # Recréer — l'API recrée au prochain sync, on trigger via self
        r2 = httpx.post("http://127.0.0.1:8000/api/meili/sync-all", timeout=120,
                        headers={"Authorization": f"Bearer {os.getenv('SECRET_KEY', '')}"})
        if r2.status_code < 300:
            return {"status": "ok", "message": "Réindexation lancée"}
        return {"status": "ok", "message": "Index supprimé, réindexation en cours au prochain sync"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
