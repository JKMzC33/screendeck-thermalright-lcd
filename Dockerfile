FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY screendeck ./screendeck
COPY themes ./themes
COPY docs ./docs

RUN pip install . \
    && useradd --system --uid 10001 --home /data screendeck \
    && mkdir -p /data && chown screendeck /data

USER screendeck
EXPOSE 8087
ENTRYPOINT ["screendeck"]
CMD ["run", "-c", "/data/config.json"]
