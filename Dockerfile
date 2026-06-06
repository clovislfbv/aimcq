FROM python:3.11-slim

WORKDIR /app

# Install Python deps first for better layer caching
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy app source
COPY app.py ./
COPY templates ./templates
COPY DejaVuSerif.ttf ./

# App writes these folders at runtime
RUN mkdir -p uploads results

ENV PYTHONUNBUFFERED=1

EXPOSE 8000

# Serve Flask app via Gunicorn (production-style)
# timeout=300: France Student auth can be slow
# workers=2: single worker can block on API calls
CMD ["gunicorn", "-b", "0.0.0.0:8000", "-w", "2", "--timeout", "300", "app:app"]
