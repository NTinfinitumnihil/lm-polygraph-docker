#!/bin/bash

# Test script for LM-Polygraph Docker deployment on Unraid

echo "Testing LM-Polygraph Docker image..."

# Run with minimal configuration for testing
docker run \
  -d \
  --name='lm-polygraph-test' \
  --net='bridge' \
  -e REDIS_HOST="10.72.0.150" \
  -e REDIS_PORT="6379" \
  -e MODEL_DTYPE="float16" \
  -e MODEL_QUANTIZATION="4bit" \
  -p 8080:8080 \
  -p 8081:8081 \
  ghcr.io/ntinfinitumnihil/lm-polygraph:latest

echo "Container started. Check status with: docker ps"
echo "View logs with: docker logs lm-polygraph-test"
echo "Stop and remove with: docker stop lm-polygraph-test && docker rm lm-polygraph-test"
