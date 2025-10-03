FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY controller/ ./controller/
COPY haproxy/ ./haproxy/

# Create state directory
RUN mkdir -p /app/state

# Expose API port
EXPOSE 8000

# Run FastAPI application
CMD ["uvicorn", "controller.main:app", "--host", "0.0.0.0", "--port", "8000"]
