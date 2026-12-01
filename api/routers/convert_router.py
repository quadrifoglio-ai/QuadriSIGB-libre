from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import Response
from importers.parsers import (
    parse_unimarc_iso, parse_marcxml, parse_marc21, parse_dublincore
)
from importers.exporters import (
    notices_to_unimarc_iso, notices_to_marc21_iso,
    notices_to_marcxml, notices_to_dublincore
)

router = APIRouter(prefix="/api/convert", tags=["convert"])

INPUT_PARSERS = {
    "unimarc":    (parse_unimarc_iso, "application/octet-stream", ".mrc"),
    "intermarc":  (parse_unimarc_iso, "application/octet-stream", ".mrc"),
    "marc21":     (parse_marc21,      "application/octet-stream", ".mrc"),
    "marcxml":    (parse_marcxml,     "application/xml",          ".xml"),
    "dublincore": (parse_dublincore,  "application/xml",          ".xml"),
}

OUTPUT_SERIALIZERS = {
    "unimarc":    (notices_to_unimarc_iso, "application/octet-stream", ".mrc"),
    "marc21":     (notices_to_marc21_iso,  "application/octet-stream", ".mrc"),
    "marcxml_uni":(lambda n: notices_to_marcxml(n, "unimarc"), "application/xml", "_unimarc.xml"),
    "marcxml_m21":(lambda n: notices_to_marcxml(n, "marc21"),  "application/xml", "_marc21.xml"),
    "dublincore": (notices_to_dublincore,  "application/xml",  "_dc.xml"),
}


@router.post("")
async def convert(
    file: UploadFile = File(...),
    input_format: str  = Form(...),
    output_format: str = Form(...),
):
    if input_format not in INPUT_PARSERS:
        raise HTTPException(400, f"Format source inconnu : {input_format}")
    if output_format not in OUTPUT_SERIALIZERS:
        raise HTTPException(400, f"Format cible inconnu : {output_format}")

    data = await file.read()

    parser, _, _ = INPUT_PARSERS[input_format]
    try:
        notices = parser(data)
    except Exception as e:
        raise HTTPException(422, f"Erreur de parsing ({input_format}) : {e}")

    if not notices:
        raise HTTPException(422, "Aucune notice trouvée dans le fichier source.")

    serializer, mime, ext = OUTPUT_SERIALIZERS[output_format]
    try:
        out_data = serializer(notices)
    except Exception as e:
        raise HTTPException(500, f"Erreur de conversion vers {output_format} : {e}")

    stem = file.filename.rsplit(".", 1)[0] if file.filename else "export"
    filename = f"{stem}_converti{ext}"

    return Response(
        content=out_data,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Records-Count": str(len(notices)),
        },
    )


@router.get("/formats")
def list_formats():
    return {
        "input":  list(INPUT_PARSERS.keys()),
        "output": list(OUTPUT_SERIALIZERS.keys()),
    }
