# Stage 1: Build mobile-first React + Tailwind PWA
FROM node:22-slim AS web-build
WORKDIR /app/frontend
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: Cloud backend with FFmpeg + Noto Sans Tamil
FROM python:3.12-slim
WORKDIR /app

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ffmpeg \
    fonts-noto-core \
    fonts-lohit-taml \
    libharfbuzz0b \
    libfribidi0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY assets/ ./assets/
COPY backend/ ./backend/
COPY --from=web-build /app/frontend/dist ./frontend/dist

ENV PORT=8080
ENV STORAGE_DIR=/app/storage
EXPOSE 8080

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT}"]
