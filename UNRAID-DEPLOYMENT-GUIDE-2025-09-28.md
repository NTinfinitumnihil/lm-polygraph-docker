# LM-Polygraph Unraid Deployment Guide - 2025-09-28

## Current Status

✅ **Docker Image Built**: 8.56GB image with PyTorch 2.1.0 CUDA 11.8
🔄 **Pushing to Registry**: ghcr.io/ntinfinitumnihil/lm-polygraph:latest
✅ **Memory Optimizations Applied**: float16, 4-bit quantization, aggressive cleanup
✅ **Redis Ready**: 10.72.0.150:6379 accessible on Unraid

## Quick Test Deployment

Since the image push is taking time, you can test with the local image first:

```bash
# On your Unraid server, pull the image (once push completes)
docker pull ghcr.io/ntinfinitumnihil/lm-polygraph:latest

# Or if you have the image locally, save and transfer it:
# On this machine:
docker save lm-polygraph:latest | gzip > lm-polygraph.tar.gz
# Transfer to Unraid, then load:
docker load < lm-polygraph.tar.gz
```

## Unraid Docker Run Command

The command that failed earlier needs GPU support. Here's the corrected version:

```bash
docker run \
  -d \
  --name='lm-polygraph' \
  --runtime=nvidia \
  --gpus all \
  --net='bridge' \
  --pids-limit 2048 \
  -e TZ="America/Los_Angeles" \
  -e HOST_OS="Unraid" \
  -e REDIS_HOST="10.72.0.150" \
  -e REDIS_PORT="6379" \
  -e MODEL_DTYPE="float16" \
  -e MODEL_QUANTIZATION="4bit" \
  -e NVIDIA_VISIBLE_DEVICES="0" \
  -e CUDA_VISIBLE_DEVICES="0" \
  -v /mnt/user/appdata/lm-polygraph/models:/models \
  -v /mnt/user/appdata/lm-polygraph/cache:/cache \
  -p 8080:8080 \
  -p 8081:8081 \
  ghcr.io/ntinfinitumnihil/lm-polygraph:latest
```

## Required Preparation

1. **Create directories on Unraid**:
```bash
mkdir -p /mnt/user/appdata/lm-polygraph/models
mkdir -p /mnt/user/appdata/lm-polygraph/cache
```

2. **Copy ORCA-trained Falcon 7B model** to `/mnt/user/appdata/lm-polygraph/models/`

3. **Ensure NVIDIA Docker runtime is installed**:
   - Install NVIDIA Driver plugin from Unraid Community Apps
   - Install NVIDIA Docker Runtime from Community Apps

## Testing the Deployment

Once running, test the service:

```bash
# Check health
curl http://10.72.0.150:8080/health

# Test uncertainty scoring
curl -X POST http://10.72.0.150:8080/api/polygraph \
  -H "Content-Type: application/json" \
  -d '{
    "text": "The capital of France is Paris.",
    "context": {"source": "test"}
  }'
```

## Monitoring

- **Dashboard**: http://10.72.0.150:8081
- **Logs**: `docker logs lm-polygraph`
- **Redis Queue**: Monitor via dashboard

## Troubleshooting

### If "image not found" error:
The image is still being pushed to GitHub Container Registry (8.56GB takes time).
Options:
1. Wait for push to complete
2. Build locally on Unraid (requires 20GB+ free space)
3. Transfer the image as a tar file

### If GPU not detected:
Ensure NVIDIA runtime is properly configured:
```bash
docker run --rm --runtime=nvidia --gpus all nvidia/cuda:11.8.0-base-ubuntu20.04 nvidia-smi
```

### If memory issues persist:
Reduce batch size further:
```bash
-e MAX_BATCH_SIZE="1"
```

## Next Steps

1. **Wait for image push to complete** (checking progress in background)
2. **Deploy to Unraid** using the corrected command above
3. **Update themis-bridge** to use new endpoint (already done in .env)
4. **Load ORCA models** and test with real requests

## Architecture Recap

```
themis-bridge (port 8765)
    ↓ HTTP POST /api/polygraph
LM-Polygraph Docker (10.72.0.150:8080)
    ↓ Queue to Redis
Redis (10.72.0.150:6379)
    ↓ Process async
LM-Polygraph Worker Thread
    ↓ Return result
Client gets response or request_id
```

---
*Image push status: In progress (8.56GB to ghcr.io)*