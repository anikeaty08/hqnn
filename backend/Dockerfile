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
# Extras per image: the API needs chem + ai; ML training lives in the heavy image.
ARG EXTRAS="chem,ai"
RUN pip install ".[${EXTRAS}]"
RUN useradd --uid 10001 --no-create-home app && chown -R app /srv
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]
