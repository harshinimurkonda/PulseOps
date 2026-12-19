FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m pulse && mkdir data && chown pulse data
COPY app.py monitor.py forecast.py engine.py insights.py ./
COPY static ./static
USER pulse
ENV CONTAINER=1
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
