#!/bin/bash

# Build script for LM-Polygraph Docker image
set -e

echo "🔨 Building LM-Polygraph Docker image..."

# Build the image
docker build -t lm-polygraph:latest .
docker tag lm-polygraph:latest ghcr.io/ntinfinitumnihil/lm-polygraph:latest

echo "✅ Build complete!"
echo ""
echo "📦 To test locally with Redis:"
echo "  docker run -d --name test-redis redis:alpine"
echo "  docker run --rm -it --gpus all \\"
echo "    -e REDIS_HOST=test-redis \\"
echo "    -e MODEL_DTYPE=float16 \\"
echo "    -e MODEL_QUANTIZATION=4bit \\"
echo "    -p 8080:8080 -p 8081:8081 \\"
echo "    --link test-redis:test-redis \\"
echo "    lm-polygraph:latest"
echo ""
echo "📤 To push to GitHub Container Registry:"
echo "  docker push ghcr.io/ntinfinitumnihil/lm-polygraph:latest"