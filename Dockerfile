FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY niceflux ./niceflux
# The base image ships the stdlib without .pyc files, and the non-root user can't write them, so every
# healthcheck recompiled ~90 modules from source (~6x the CPU). Compile them once here.
RUN python -m compileall -q /usr/local/lib/python3.12 /app/niceflux > /dev/null

RUN useradd --system --uid 10001 niceflux
USER niceflux

EXPOSE 8000
HEALTHCHECK --interval=2m --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)" || exit 1

ENTRYPOINT ["python", "-m", "niceflux"]
CMD ["serve"]

LABEL org.opencontainers.image.source="https://github.com/ty-fi/niceflux" \
      org.opencontainers.image.description="A calmer way to browse your Miniflux feeds" \
      org.opencontainers.image.licenses="MIT"
