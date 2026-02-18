# Use Python 3.11 slim image for smaller size and compatibility
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
# ffmpeg: for video/audio conversion
# libsm6, libxext6: often needed for opencv-python-headless or moviepy dependencies
RUN apt-get update && apt-get install -y \
    ffmpeg \
    libsm6 \
    libxext6 \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first to leverage Docker cache
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application
# We copy everything because we'll use .dockerignore to exclude what we don't want
COPY . .

# Expose port 8000
EXPOSE 8000

# Run the application
CMD ["python", "-m", "backend.main"]
