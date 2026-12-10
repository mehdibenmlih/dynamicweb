FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
ENV PORT=5000
EXPOSE 5000
HEALTHCHECK --interval=10s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:5000/health')"
CMD ["sh", "-c", "gunicorn -w ${WORKERS:-2} --threads 4 -b 0.0.0.0:${PORT} --timeout 60 app:app"]
