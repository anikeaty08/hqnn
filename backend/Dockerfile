# One image, two entrypoints (the API and the worker import the same package).
#   API:     uvicorn app.main:app            (ECS Fargate)
#   Worker:  python -m app.worker --queue cpu (ECS Fargate)
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends libxrender1 libxext6 libsm6 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
# Extras per image: API/CPU use chem + ai; isolated retrosynthesis uses `EXTRAS=retro`.
ARG EXTRAS="chem,ai"
RUN pip install ".[${EXTRAS}]" \
    && if [ "${EXTRAS}" = "retro" ]; then mkdir -p /srv/aizynth && python -m app.tools.aizynth_assets /srv/aizynth; fi
# AiZynthFinder's RDKit runtime requires NumPy 1.x; recent PyArrow releases require NumPy 2.x
# and make Dask (imported by rxnutils) fail before retrosynthesis starts.
RUN if [ "${EXTRAS}" = "retro" ]; then pip install "pyarrow<20"; fi
RUN useradd --uid 10001 --no-create-home app && mkdir -p /srv/aizynth && chown -R app /srv
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]
