FROM python:3.12-slim

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Create a directory for application data
RUN mkdir -p /app/data

# Expose application ports
EXPOSE 8000 8001

# Default command: start Room Booking Service
CMD ["uvicorn", "service:app", "--host", "0.0.0.0", "--port", "8000"]