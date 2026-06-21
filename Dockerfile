# TR-KIMS AI Agent — Docker Container
# Zero-budget containerization: runs on any machine with Docker installed
# Build: docker build -t tr-kims-agent .
# Run:   docker run --env-file .env tr-kims-agent

FROM python:3.11-slim

# Metadata
LABEL maintainer="TR-KIMS AI Agent"
LABEL description="EHR DIS TAT Report Automation — Zero Budget"

# Set working directory
WORKDIR /app

# Install system dependencies (minimal)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY agent/ ./agent/
COPY agent_runner.py .

# Create required directories
RUN mkdir -p data output logs

# Default: run once immediately
# Override with: docker run ... tr-kims-agent python agent_runner.py --schedule
CMD ["python", "agent_runner.py"]
