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
# Most of a check is starting Python, so keep the rest small: a bare socket instead of urllib (which
# imports ssl, email and http.client), no site packages (-S), and a check every 5 minutes. During
# the start period it checks every 5 seconds, so a new container shows healthy within seconds
# (Docker 25 and later; older versions ignore --start-interval).
HEALTHCHECK --interval=5m --timeout=5s --start-period=30s --start-interval=5s \
  CMD ["python", "-I", "-S", "-c", "import os,socket,sys; s=socket.create_connection(('127.0.0.1', int(os.environ.get('PORT') or 8000)), 4); s.sendall(b'GET /healthz HTTP/1.0\\r\\nHost: localhost\\r\\n\\r\\n'); sys.exit(0 if s.makefile('rb').readline().split()[1:2] == [b'200'] else 1)"]

ENTRYPOINT ["python", "-m", "niceflux"]
CMD ["serve"]

LABEL org.opencontainers.image.source="https://github.com/ty-fi/niceflux" \
      org.opencontainers.image.description="A calmer way to browse your Miniflux feeds" \
      org.opencontainers.image.licenses="MIT"
