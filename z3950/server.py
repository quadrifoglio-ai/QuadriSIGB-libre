"""
Serveur Z39.50 (ANSI/NISO Z39.50-2003) — QuadriSIGB.

Service TCP autonome (port 2100 par défaut, mappé 210 côté hôte) exposant le
catalogue à des clients Z39.50 tiers (autres SIGB, CCFr, outils de dérivation).
Gère Init / Search (RPN Type-1, jeu Bib-1) / Present (UNIMARC/USMARC ISO 2709,
MARCXML, SUTRS) / Close. Lecture seule.

Architecture calquée sur le service SIP2 (conteneur dédié, asyncio, même base).
"""
import asyncio
import logging
import os
import sys

import ber
import apdu
import backend
import present_pyz
from db import get_conn, wait_for_db

HOST = os.getenv("Z3950_HOST", "0.0.0.0")
PORT = int(os.getenv("Z3950_PORT", "2100"))
DEFAULT_DB = os.getenv("Z3950_DATABASE", "quadrisigb")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
MAX_PRESENT = 50  # garde-fou : nb max d'enregistrements par Present


async def _read_element(reader: asyncio.StreamReader) -> bytes:
    """Lit un APDU BER complet (tag + longueur définie + contenu) sur le flux."""
    first = await reader.readexactly(1)
    tag = bytearray(first)
    if (first[0] & 0x1F) == 0x1F:  # tag forme longue
        while True:
            b = await reader.readexactly(1)
            tag += b
            if not (b[0] & 0x80):
                break
    lb = await reader.readexactly(1)
    lenbytes = bytearray(lb)
    if lb[0] < 0x80:
        length = lb[0]
    else:
        n = lb[0] & 0x7F
        ext = await reader.readexactly(n)
        lenbytes += ext
        length = int.from_bytes(ext, "big")
    content = await reader.readexactly(length)
    return bytes(tag) + bytes(lenbytes) + content


def _dispatch(buf: bytes, session: dict) -> bytes:
    kind = apdu.pdu_kind(buf)
    logging.debug("PDU reçu: %d octets, tête=%s, kind=%s", len(buf), buf[:8].hex(), kind)
    if kind == apdu.INIT_RQ:
        req = apdu.decode_init(buf)
        session["ref"] = req.get("reference_id")
        logging.info("Init from %s", req.get("implementation_name") or "?")
        return apdu.encode_init_response(req.get("reference_id"))

    if kind == apdu.SEARCH_RQ:
        req = apdu.decode_search(buf)
        conn = get_conn()
        try:
            ids = backend.search(conn, req.get("rpn"))
        finally:
            conn.close()
        name = req.get("result_set_name") or "default"
        session.setdefault("sets", {})[name] = ids
        logging.info("Search '%s' RPN=%s → %d notice(s)", name, req.get("rpn"), len(ids))
        return apdu.encode_search_response(req.get("reference_id"), len(ids),
                                           records=None, dbname=DEFAULT_DB)

    if kind == apdu.PRESENT_RQ:
        req = apdu.decode_present(buf)
        ids = session.get("sets", {}).get(req.get("result_set_id") or "default", [])
        start = max(1, req.get("start", 1))
        count = min(req.get("count", 1), MAX_PRESENT)
        slice_ids = ids[start - 1: start - 1 + count]
        records = []
        if slice_ids:
            conn = get_conn()
            try:
                zmap = backend.load_zones(conn, slice_ids)
            finally:
                conn.close()
            for nid in slice_ids:
                rec = zmap.get(nid)
                if rec:
                    records.append(backend.serialize(rec, req.get("preferred_syntax")))
        next_pos = start + len(records)
        logging.info("Present %d..%d → %d enr.", start, start + count - 1, len(records))
        # Encodage Present via la pile ASN.1 de PyZ3950 vendorisée (yaz-compatible).
        # Init/Search restent sur le codec maison (apdu) qui, eux, fonctionnent.
        return present_pyz.encode_present_response(req.get("reference_id"), records, next_pos,
                                                   dbname=DEFAULT_DB)

    if kind == apdu.CLOSE:
        return None  # le client ferme

    logging.warning("PDU non géré : tag=%s", kind)
    return apdu.encode_close(session.get("ref"), reason=4, info="PDU non supporté")


async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    addr = writer.get_extra_info("peername")
    logging.info("Z39.50 connect %s", addr)
    session: dict = {}
    try:
        while True:
            try:
                buf = await asyncio.wait_for(_read_element(reader), timeout=300)
            except (asyncio.IncompleteReadError, asyncio.TimeoutError):
                break
            try:
                resp = await asyncio.to_thread(_dispatch, buf, session)
            except Exception as e:
                logging.exception("Erreur de traitement : %s", e)
                resp = apdu.encode_close(session.get("ref"), reason=2, info=str(e)[:100])
            if resp is None:
                break
            writer.write(resp)
            await writer.drain()
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logging.exception("Connexion en erreur : %s", e)
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass
        logging.info("Z39.50 disconnect %s", addr)


async def main():
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-8s %(message)s",
        stream=sys.stdout,
    )
    logging.info("Waiting for DB...")
    await asyncio.to_thread(wait_for_db)
    server = await asyncio.start_server(handle_client, HOST, PORT)
    logging.info("Z39.50 server listening on %s:%s (db=%s)", HOST, PORT, DEFAULT_DB)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
