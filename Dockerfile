FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app/backend
COPY backend/ ./
RUN pip install --no-cache-dir . "r4pm>=0.7"
COPY --from=web /web/dist /app/frontend/dist
ENV FLOWMIND_DATA_DIR=/data FLOWMIND_DATABASE_URL=sqlite:////data/flowmind.db FLOWMIND_FRONTEND_DIST=/app/frontend/dist FLOWMIND_LLM_PROVIDER=offline
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "flowmind.api:app", "--host", "0.0.0.0", "--port", "8000"]
