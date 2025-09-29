FROM pytorch/pytorch:2.1.0-cuda11.8-cudnn8-runtime

# Install system dependencies
RUN apt-get update && apt-get install -y \
    python3-pip \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Install Python dependencies with memory-optimized versions
RUN pip install --no-cache-dir \
    flask==3.0.0 \
    transformers==4.36.0 \
    accelerate==0.25.0 \
    bitsandbytes==0.41.3 \
    sentencepiece==0.1.99 \
    protobuf==4.25.1 \
    redis==5.0.1 \
    huggingface-hub==0.19.4 \
    scipy \
    safetensors

# Copy the service code
COPY lm-polygraph-service.py /app/

# Create directories
RUN mkdir -p /models /cache

# Environment variables for memory optimization
ENV PYTORCH_CUDA_ALLOC_CONF=max_split_size_mb:128
ENV TRANSFORMERS_CACHE=/cache
ENV HF_HOME=/cache
ENV CUDA_VISIBLE_DEVICES=0
ENV PYTHONUNBUFFERED=1

# Default to float16 for 6GB VRAM
ENV MODEL_DTYPE=float16
ENV MODEL_QUANTIZATION=4bit

# Expose ports
EXPOSE 8080 8081

# Run the service
CMD ["python", "-u", "lm-polygraph-service.py"]