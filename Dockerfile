# Used by Railway. Pure standard library, so no pip install needed.
FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV PYTHONUNBUFFERED=1
# Railway sets PORT; app.py then starts the public, per-visitor demo.
CMD ["python", "app.py"]
