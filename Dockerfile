FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json ./
RUN npm install
COPY frontend ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV SENTERO_DEVICE_MANAGER_HOST=0.0.0.0
ENV SENTERO_DEVICE_MANAGER_PORT=8090
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r ./backend/requirements.txt
COPY backend ./backend
COPY --from=frontend /app/frontend/dist ./frontend/dist
WORKDIR /app/backend
EXPOSE 8090
CMD ["sh", "-c", "mkdir -p data && alembic upgrade head && uvicorn app.main:app --host ${SENTERO_DEVICE_MANAGER_HOST} --port ${SENTERO_DEVICE_MANAGER_PORT}"]

