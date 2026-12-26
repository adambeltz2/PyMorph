FROM python:3.12-slim

# Include optional packages in the image, for example:
#   docker build --build-arg PYMORPH_EXTRAS=cloud,mysql,secrets -t pymorph-studio .
# Values: cloud (S3 and SFTP), mysql, sqlserver, secrets. Use "all" for every extra.
ARG PYMORPH_EXTRAS=""

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYMORPH_HOST=0.0.0.0 \
    PORT=3000 \
    PYMORPH_DATA_DIR=/app/.pymorph_data

WORKDIR /app

COPY . .
RUN set -eu; \
    if [ "$PYMORPH_EXTRAS" = "all" ]; then \
      python -m pip install --no-cache-dir ".[cloud,mysql,sqlserver,secrets]"; \
    elif [ -n "$PYMORPH_EXTRAS" ]; then \
      python -m pip install --no-cache-dir ".[$PYMORPH_EXTRAS]"; \
    else \
      python -m pip install --no-cache-dir .; \
    fi; \
    useradd --create-home --uid 10001 pymorph \
    && mkdir -p /app/projects /app/.pymorph_data /data \
    && chown -R pymorph:pymorph /app /data

USER 10001:10001

EXPOSE 3000
VOLUME ["/app/projects", "/app/.pymorph_data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/api/health', timeout=4).read()"]

CMD ["pymorph", "--host", "0.0.0.0", "--port", "3000", "--no-browser"]
