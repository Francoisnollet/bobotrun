# Image bobotrun : API LangServe (port 8000) + interface Gradio (port 7860).
# Aucune cle dans l'image : elles sont fournies au lancement (docker run -e ...).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BOBOTRUN_HOST=0.0.0.0 \
    BOBOTRUN_UI_HOST=0.0.0.0 \
    BOBOTRUN_API_URL=http://127.0.0.1:8000 \
    GRADIO_ANALYTICS_ENABLED=False

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Utilisateur sans droits d'administrateur
RUN useradd --create-home --uid 10001 bobotrun

# Seulement les fichiers necessaires, un par un
COPY agent.py /app/agent.py
COPY server.py /app/server.py
COPY app.py /app/app.py
COPY start.py /app/start.py
COPY style.py /app/style.py
COPY static/JetBrainsMono-latin.woff2 /app/static/JetBrainsMono-latin.woff2
COPY static/SpaceGrotesk-latin.woff2 /app/static/SpaceGrotesk-latin.woff2
COPY static/LICENSES.txt /app/static/LICENSES.txt

# Dossier des journaux, a monter en volume ; il n'est utilise que si
# BOBOTRUN_DATA_DIR est definie au deploiement (jamais ici).
RUN mkdir /app/data && chown bobotrun /app/data && chmod 700 /app/data

USER bobotrun

EXPOSE 8000 7860

CMD ["python", "start.py"]
