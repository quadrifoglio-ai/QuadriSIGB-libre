"""
OCR + extraction ALTO pour les documents patrimoniaux (PDF, images).

Stack :
    - PDF  : ocrmypdf (Tesseract sous le capot) → PDF/A + sidecar ALTO XML
    - JPG/PNG/TIFF : pytesseract.image_to_alto_xml()

Stockage :
    - PDF OCRisé          → /app/uploads/notice_images/<notice_id>/<basename>.ocr.pdf
    - ALTO XML            → /app/uploads/notice_images/<notice_id>/<basename>.alto.xml

Détection « déjà OCRisé » : on tente pdftotext sur le PDF d'origine ; au-delà
de 50 caractères extraits par page en moyenne, on considère que la couche texte
est présente et on saute l'OCR (génération d'ALTO depuis le texte existant).

Indexation : chaque mot reconnu est poussé dans l'index Meilisearch
`ocr_words` avec ses coordonnées (page, x, y, w, h) — voir ocr_index.py.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from lxml import etree

logger = logging.getLogger(__name__)

IMAGES_DIR = Path("/app/uploads/notice_images")
DEFAULT_LANGS = "fra+frk"  # fra-old (frk) utile pour les fonds anciens (typographie d'époque)
SKIP_TEXT_THRESHOLD_CHARS_PER_PAGE = 50

_executor = ThreadPoolExecutor(max_workers=2)

# Namespaces ALTO
_ALTO_NS = {
    "v3": "http://www.loc.gov/standards/alto/ns-v3#",
    "v4": "http://www.loc.gov/standards/alto/ns-v4#",
}


# ── DTO ──────────────────────────────────────────────────────────────────────


@dataclass
class OcrWord:
    page: int
    text: str
    x: int
    y: int
    w: int
    h: int
    confidence: float = 0.0
    line_id: str | None = None


@dataclass
class OcrResult:
    notice_image_id: int
    alto_path: Path
    pages: int
    words_count: int
    lang: str
    skipped_existing_text: bool = False


# ── Helpers fichiers ─────────────────────────────────────────────────────────


def _image_paths(notice_id: int, filename: str) -> tuple[Path, Path, Path]:
    base = IMAGES_DIR / str(notice_id) / filename
    stem = base.with_suffix("")
    alto = stem.with_suffix(".alto.xml")
    ocr_pdf = stem.with_suffix(".ocr.pdf")
    return base, alto, ocr_pdf


def _pdf_has_text(pdf_path: Path) -> bool:
    """Heuristique : si pdftotext extrait > 50 chars / page en moyenne, on saute."""
    try:
        out = subprocess.run(
            ["pdftotext", "-layout", str(pdf_path), "-"],
            capture_output=True, text=True, timeout=30,
        )
        if out.returncode != 0:
            return False
        text = out.stdout or ""
        # Nombre de pages (rough)
        pages = max(1, text.count("\f") + 1)
        avg = len(text.strip()) / pages
        return avg >= SKIP_TEXT_THRESHOLD_CHARS_PER_PAGE
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


# ── OCR PDF ──────────────────────────────────────────────────────────────────


def _ocr_pdf(src: Path, ocr_pdf: Path, alto: Path, lang: str) -> tuple[int, bool]:
    """Lance ocrmypdf, retourne (nb_pages, skipped)."""
    if _pdf_has_text(src):
        # Le PDF a déjà du texte ; on extrait du texte page par page pour l'index,
        # mais sans nouvelle OCR. On crée un ALTO « léger » à partir de pdftotext -bbox-layout.
        _alto_from_pdftotext(src, alto)
        # nb pages via pdfinfo
        pages = _pdf_page_count(src)
        return pages, True

    cmd = [
        "ocrmypdf",
        "--language", lang,
        "--sidecar", str(alto.with_suffix(".sidecar.txt")),
        "--alto",                # → ALTO XML par page
        "--skip-text",            # si une page a déjà du texte, ne pas la repasser
        "--quiet",
        str(src),
        str(ocr_pdf),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if proc.returncode != 0:
        raise RuntimeError(f"ocrmypdf a échoué (code {proc.returncode}): {proc.stderr.strip()}")

    # ocrmypdf --alto crée un fichier <pdf>.alto.xml à côté du PDF de sortie.
    produced = ocr_pdf.with_suffix(".alto.xml")
    if produced.exists() and produced != alto:
        shutil.move(str(produced), str(alto))
    pages = _pdf_page_count(ocr_pdf if ocr_pdf.exists() else src)
    return pages, False


def _pdf_page_count(pdf_path: Path) -> int:
    try:
        out = subprocess.run(
            ["pdfinfo", str(pdf_path)],
            capture_output=True, text=True, timeout=15,
        )
        for line in out.stdout.splitlines():
            if line.startswith("Pages:"):
                return int(line.split(":", 1)[1].strip())
    except Exception:
        pass
    return 1


def _alto_from_pdftotext(src: Path, alto: Path):
    """Construit un ALTO minimal à partir de `pdftotext -bbox-layout`."""
    out = subprocess.run(
        ["pdftotext", "-bbox-layout", str(src), "-"],
        capture_output=True, text=True, timeout=60,
    )
    # pdftotext -bbox-layout produit un HTML avec balises <word xMin=... yMin=...>.
    # On reformatte en ALTO v4 minimal.
    root = etree.Element("{http://www.loc.gov/standards/alto/ns-v4#}alto", nsmap={None: _ALTO_NS["v4"]})
    layout = etree.SubElement(root, "{http://www.loc.gov/standards/alto/ns-v4#}Layout")
    page_idx = 0
    current_page = None
    for line in (out.stdout or "").splitlines():
        s = line.strip()
        if s.startswith("<page"):
            page_idx += 1
            current_page = etree.SubElement(
                layout, "{http://www.loc.gov/standards/alto/ns-v4#}Page",
                ID=f"page_{page_idx}", PHYSICAL_IMG_NR=str(page_idx),
            )
        elif s.startswith("<word") and current_page is not None:
            # <word xMin="..." yMin="..." xMax="..." yMax="...">text</word>
            try:
                attrs_part, _, rest = s[5:].partition(">")
                text_part = rest.rpartition("</word>")[0]
                attrs = dict(
                    a.split("=", 1) for a in attrs_part.strip().split()
                    if "=" in a
                )
                clean = lambda v: float(v.strip().strip('"'))
                x_min, y_min = clean(attrs.get("xMin", "0")), clean(attrs.get("yMin", "0"))
                x_max, y_max = clean(attrs.get("xMax", "0")), clean(attrs.get("yMax", "0"))
                etree.SubElement(
                    current_page, "{http://www.loc.gov/standards/alto/ns-v4#}String",
                    CONTENT=text_part,
                    HPOS=str(int(x_min)), VPOS=str(int(y_min)),
                    WIDTH=str(int(max(0, x_max - x_min))),
                    HEIGHT=str(int(max(0, y_max - y_min))),
                )
            except Exception:
                continue
    alto.write_bytes(etree.tostring(root, pretty_print=True, xml_declaration=True, encoding="UTF-8"))


# ── OCR image isolée ─────────────────────────────────────────────────────────


def _ocr_image(src: Path, alto: Path, lang: str) -> int:
    """OCR d'une image unique → écrit ALTO XML, retourne nb pages (=1)."""
    import pytesseract
    xml = pytesseract.image_to_alto_xml(str(src), lang=lang)
    if isinstance(xml, bytes):
        alto.write_bytes(xml)
    else:
        alto.write_text(xml, encoding="utf-8")
    return 1


# ── Parsing ALTO → mots ──────────────────────────────────────────────────────


def parse_alto(alto_path: Path) -> Iterable[OcrWord]:
    """Yields OcrWord depuis un ALTO XML (v3 ou v4)."""
    if not alto_path.exists():
        return
    tree = etree.parse(str(alto_path))
    root = tree.getroot()
    # Détection namespace
    ns_uri = root.tag.split("}")[0].lstrip("{") if "}" in root.tag else ""
    ns = {"a": ns_uri} if ns_uri else {}
    page_xpath = ".//a:Page" if ns else ".//Page"
    string_xpath = ".//a:String" if ns else ".//String"
    textline_xpath = ".//a:TextLine" if ns else ".//TextLine"

    for page_idx, page in enumerate(root.findall(page_xpath, ns), start=1):
        physical = page.get("PHYSICAL_IMG_NR")
        try:
            page_num = int(physical) if physical else page_idx
        except ValueError:
            page_num = page_idx
        for line in page.findall(textline_xpath, ns) or [page]:
            line_id = line.get("ID")
            for s in line.findall(string_xpath, ns):
                content = s.get("CONTENT") or ""
                if not content.strip():
                    continue
                try:
                    yield OcrWord(
                        page=page_num,
                        text=content,
                        x=int(float(s.get("HPOS", 0))),
                        y=int(float(s.get("VPOS", 0))),
                        w=int(float(s.get("WIDTH", 0))),
                        h=int(float(s.get("HEIGHT", 0))),
                        confidence=float(s.get("WC", 0) or 0),
                        line_id=line_id,
                    )
                except ValueError:
                    continue


# ── Orchestrateur ────────────────────────────────────────────────────────────


def run_ocr(notice_image_id: int, conn, lang: str = DEFAULT_LANGS) -> OcrResult:
    """
    OCR du fichier rattaché à la notice_image_id.

    Met à jour `notice_images` (ocr_status, ocr_alto_path, ocr_lang, ocr_words_count, ocr_at)
    et indexe les mots dans Meilisearch.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, notice_id, filename, mime_type FROM notice_images WHERE id=%s",
        (notice_image_id,),
    )
    img = cur.fetchone()
    cur.close()
    if not img:
        raise ValueError(f"notice_image #{notice_image_id} introuvable")

    src, alto, ocr_pdf = _image_paths(img["notice_id"], img["filename"])
    if not src.exists():
        raise FileNotFoundError(f"Fichier source absent : {src}")

    _set_status(conn, notice_image_id, "processing")

    t0 = time.monotonic()
    try:
        mime = (img.get("mime_type") or "").lower()
        if mime == "application/pdf" or src.suffix.lower() == ".pdf":
            pages, skipped = _ocr_pdf(src, ocr_pdf, alto, lang)
        elif mime.startswith("image/") or src.suffix.lower() in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}:
            pages = _ocr_image(src, alto, lang)
            skipped = False
        else:
            raise RuntimeError(f"Type non supporté pour OCR : {mime}")

        words = list(parse_alto(alto))
        # Indexation Meilisearch (best-effort)
        try:
            from services.ocr_index import index_words
            index_words(notice_image_id=img["id"], notice_id=img["notice_id"], words=words, lang=lang)
        except Exception as e:
            logger.warning(f"[ocr] indexation Meilisearch en erreur pour image #{notice_image_id} : {e}")

        _update_image_ocr(
            conn, notice_image_id,
            alto_path=str(alto.relative_to(IMAGES_DIR.parent)) if IMAGES_DIR.parent in alto.parents else str(alto),
            lang=lang, words_count=len(words), status="done",
        )
        elapsed = time.monotonic() - t0
        logger.info(
            f"[ocr] image #{notice_image_id} : {pages} page(s), {len(words)} mot(s), "
            f"lang={lang}, skipped={skipped}, {elapsed:.1f}s"
        )
        return OcrResult(
            notice_image_id=notice_image_id, alto_path=alto, pages=pages,
            words_count=len(words), lang=lang, skipped_existing_text=skipped,
        )
    except Exception as e:
        _set_status(conn, notice_image_id, "failed", error=str(e)[:500])
        raise


def run_ocr_async(notice_image_id: int, conn_factory, lang: str = DEFAULT_LANGS):
    """Lance run_ocr() en thread, avec une connexion DB dédiée."""

    def _task():
        conn = conn_factory()
        try:
            run_ocr(notice_image_id, conn, lang=lang)
        except Exception as e:
            logger.exception(f"[ocr] échec asynchrone image #{notice_image_id} : {e}")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    _executor.submit(_task)


# ── DB updates ───────────────────────────────────────────────────────────────


def _set_status(conn, notice_image_id: int, status: str, error: str | None = None):
    cur = conn.cursor()
    if error:
        cur.execute(
            "UPDATE notice_images SET ocr_status=%s, ocr_error=%s WHERE id=%s",
            (status, error, notice_image_id),
        )
    else:
        cur.execute(
            "UPDATE notice_images SET ocr_status=%s, ocr_error=NULL WHERE id=%s",
            (status, notice_image_id),
        )
    conn.commit()
    cur.close()


def _update_image_ocr(conn, notice_image_id: int, *, alto_path: str, lang: str,
                      words_count: int, status: str):
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE notice_images
           SET ocr_status=%s, ocr_alto_path=%s, ocr_lang=%s,
               ocr_words_count=%s, ocr_at=NOW(), ocr_error=NULL
         WHERE id=%s
        """,
        (status, alto_path, lang, words_count, notice_image_id),
    )
    conn.commit()
    cur.close()
