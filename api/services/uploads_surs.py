"""Service des fichiers déposés : un document hébergé ne s'exécute jamais dans le portail."""
import mimetypes

from starlette.staticfiles import StaticFiles

AFFICHABLES = ("image/", "audio/", "video/")


class FichiersDeposes(StaticFiles):
    """Protège tout /uploads quelle que soit l'écriture de l'adresse : le contrôle porte sur le
    fichier réellement servi, non sur le chemin demandé. Une extension se choisit au dépôt : un
    agent pourrait y poser une page. Images, sons et vidéos restent lisibles dans la page ; le
    reste se télécharge. Le SVG, qui porte des scripts, se télécharge aussi."""

    def file_response(self, full_path, stat_result, scope, status_code=200):
        reponse = super().file_response(full_path, stat_result, scope, status_code)
        reponse.headers["X-Content-Type-Options"] = "nosniff"
        reponse.headers["Content-Security-Policy"] = "sandbox"
        type_mime = mimetypes.guess_type(str(full_path))[0] or ""
        if not type_mime.startswith(AFFICHABLES) or type_mime == "image/svg+xml":
            reponse.headers["Content-Disposition"] = "attachment"
        return reponse
