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
# timeout=300: France Student auth/generation can be slow
# workers+threads: generation is mostly I/O-bound (external IA API), so threads
# keep the site responsive while another request is waiting for the IA response.
CMD ["gunicorn", "-b", "0.0.0.0:8000", "-w", "2", "--threads", "4", "--timeout", "300", "app:app"]
