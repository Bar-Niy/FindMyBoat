# Hermes FindMyBoat - Docker deployment
# Build: docker build -t hermes-findmyboat ./deploy
# Run:   docker run -d --name hermes --env-file .env -v hermes-data:/opt/hermes/data hermes-findmyboat

FROM python:3.11-slim

LABEL maintainer="FindMyBoat"
LABEL description="Hermes - AI-powered yacht market monitoring agent"

# Install system deps for Playwright
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    gnupg \
    ca-certificates \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libdbus-1-3 \
    libxkbcommon0 \
    libatspi2.0-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/hermes

# Install Python dependencies
COPY pyproject.toml .
COPY hermes/ hermes/
COPY config.yaml .

RUN pip install --no-cache-dir -e . && \
    pip install --no-cache-dir playwright && \
    playwright install chromium

# Create data directory
RUN mkdir -p /opt/hermes/data/reports

# Volume for persistent data
VOLUME ["/opt/hermes/data"]

# Default: run continuous monitoring with Telegram bot
ENTRYPOINT ["hermes"]
CMD ["run", "--interval", "6"]
