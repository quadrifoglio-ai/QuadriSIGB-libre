FROM python:3.11-slim
WORKDIR /app

# Dépendances système :
# - OCR  : tesseract-ocr (fra + frk fraktur + eng), ocrmypdf, poppler, ghostscript
# - A/V  : libmediainfo (binding pymediainfo, durée/codecs)
# - SAML : xmlsec1 + headers (signature XML des assertions, requis par python3-saml)
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-fra tesseract-ocr-frk tesseract-ocr-eng \
    ocrmypdf poppler-utils ghostscript unpaper pngquant \
    libmediainfo0v5 \
    pkg-config xmlsec1 libxmlsec1-dev libxmlsec1-openssl libxml2-dev libltdl-dev \
    yaz \
 && rm -rf /var/lib/apt/lists/*

COPY requirements-torch-cpu.txt requirements.txt ./

# Torch en variante processeur, installé AVANT le reste des dépendances.
# Ce service ne voit aucune carte graphique : la variante CUDA que PyPI sert par
# défaut ajoutait 2,7 Go de bibliothèques NVIDIA et 0,7 Go de Triton jamais
# chargés. L'index dédié aux roues processeur est le seul consulté ici, pour que
# le reste des paquets continue de venir de PyPI.
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
    -r requirements-torch-cpu.txt

# sentence-transformers demande « torch>=1.11.0 » sans borne haute : il trouve
# torch déjà satisfait et ne redescend pas la variante CUDA.
RUN pip install --no-cache-dir -r requirements.txt

# Garde-fou. Si une montée de version faisait revenir la variante GPU, la
# construction échoue ici plutôt que de livrer sans bruit un pilote inutilisé.
RUN python -c "import os, sys, sysconfig, torch; \
paquets = sysconfig.get_paths()['purelib']; \
nvidia = os.path.join(paquets, 'nvidia'); \
sys.exit('Torch est compilé pour CUDA (%s) : la variante processeur a été perdue.' % torch.version.cuda) if torch.version.cuda else None; \
sys.exit('Des bibliothèques NVIDIA sont installées dans %s : la variante processeur a été perdue.' % nvidia) if os.path.isdir(nvidia) else None; \
print('Torch %s, variante processeur confirmée.' % torch.__version__)"

# Les modèles vivent hors du dossier personnel de root : le service tourne sous le compte
# 10001, qui doit les lire.
ENV HF_HOME=/opt/modeles \
    SENTENCE_TRANSFORMERS_HOME=/opt/modeles/sentence_transformers

# Pré-télécharger les modèles d'embeddings dans l'image : le produit s'interdit
# tout appel à un service extérieur à l'exécution.
# - paraphrase-multilingual-MiniLM-L12-v2 : recherche sémantique sur le texte (notices)
# - clip-ViT-B-32 : tour visuelle de la recherche par l'image
# - clip-ViT-B-32-multilingual-v1 : tour texte alignée sur la précédente
RUN python -c "from sentence_transformers import SentenceTransformer; \
SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2'); \
SentenceTransformer('clip-ViT-B-32'); \
SentenceTransformer('clip-ViT-B-32-multilingual-v1')"

# À partir d'ici, plus aucun appel au dépôt de modèles. Les poids sont déjà dans
# l'image, mais les bibliothèques d'apprentissage automatique interrogent tout de
# même leur dépôt d'origine au premier chargement, pour voir s'il existe une
# version plus récente. Cet appel n'apporte rien, puisque la version embarquée est
# celle qu'on veut, et il fait dépendre la mise en service d'un hôte extérieur :
# le jour où celui-ci est lent ou injoignable, le conteneur met du temps à se
# lever, ou ne se lève pas. C'est une question de disponibilité.
#   HF_HUB_OFFLINE           : coupe la résolution côté huggingface_hub
#   TRANSFORMERS_OFFLINE     : coupe le même appel sur l'ancien chemin de transformers
#   HF_HUB_DISABLE_TELEMETRY : coupe l'envoi de statistiques d'usage
# Les trois sont posées après le téléchargement, sinon la construction échouerait.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1

# Garde-fou : la tour visuelle doit être présente dans l'image et savoir encoder
# une image sans réseau. Sans elle, la recherche par l'image rend une erreur 500 à
# l'exécution, et l'indexation du fonds n'indexe rien — en silence.
RUN python -c "from PIL import Image; \
from sentence_transformers import SentenceTransformer; \
v = SentenceTransformer('clip-ViT-B-32').encode([Image.new('RGB', (64, 64), 'red')], show_progress_bar=False)[0]; \
assert v.shape == (512,), v.shape; \
print('Tour visuelle CLIP embarquée et fonctionnelle hors ligne, dimension %d.' % v.shape[0])"

COPY . .
# Le code reste à root ; le compte 10001 possède seulement les dossiers où il écrit. Un
# volume neuf hérite de ce propriétaire.
RUN useradd --uid 10001 --user-group --no-create-home --home-dir /tmp --shell /usr/sbin/nologin sigb \
 && mkdir -p /app/data/semantic /app/data/clip /app/uploads /app/preprod_state \
             /app/reprise_paquets /app/reversibilite /app/temporaire \
 && chown -R 10001:10001 /app/data /app/uploads /app/preprod_state \
             /app/reprise_paquets /app/reversibilite /app/temporaire \
 && chmod 700 /app/reprise_paquets /app/reversibilite \
 && chmod -R a+rX /opt/modeles
ENV HOME=/tmp \
    MPLCONFIGDIR=/tmp/matplotlib \
    XDG_CACHE_HOME=/tmp/cache \
    PYTHONDONTWRITEBYTECODE=1
USER 10001:10001

# Garde-fou : le compte du service doit lire les modèles embarqués, sans réseau.
RUN python -c "from sentence_transformers import SentenceTransformer; \
SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2'); \
SentenceTransformer('clip-ViT-B-32'); \
print('Modèles lisibles sous le compte du service.')"

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --retries=5 --start-period=240s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=8)"]
# Un processus unique traitait les requêtes l'une après l'autre : un tir de charge
# plafonnait à une quarantaine de requêtes par seconde, quelle que soit la machine.
# Le service ouvre désormais autant de processus que la variable en demande. Le
# rechargement automatique reste au développement, dans docker-compose.dev.yml.
# Le planificateur ne tourne que dans un processus, celui qui obtient le verrou.
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers ${API_WORKERS:-4}"]
