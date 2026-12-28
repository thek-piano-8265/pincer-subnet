FROM python:3.12-slim
RUN useradd -m -u 1000 pincer
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY pincer pincer
RUN pip install --no-cache-dir ".[chain]" && mkdir /state && chown pincer /state
USER pincer
WORKDIR /state
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["pincer"]
