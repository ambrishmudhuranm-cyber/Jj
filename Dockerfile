FROM python:3.12-slim

WORKDIR /app
COPY server.py ai_modules.py assistant_model.py provider_interfaces.py provider_stubs.py requirements.txt ./
COPY index.html manifest.webmanifest offline.html privacy_policy.html sw.js ./
COPY icons ./icons
COPY test_smoke.py backup.py restore.py ./

RUN pip install --no-cache-dir -r requirements.txt \
    && python -m py_compile server.py ai_modules.py assistant_model.py provider_interfaces.py provider_stubs.py \
    && mkdir -p uploads backups data

EXPOSE 8080
ENV TALENT_FINDER_HOST=0.0.0.0
ENV PORT=8080
ENV TALENT_FINDER_DEMO_MODE=0

CMD ["python", "server.py"]
