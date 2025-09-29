# LM-Polygraph Docker for Unraid

ORCA-trained uncertainty detection service optimized for limited VRAM (6GB GTX 1660 Ti compatible).

## Problem Solved

VM 190 had a catastrophic memory leak where the Falcon 7B model grew from 4GB to 60GB+ RAM in minutes. This implementation fixes:

1. **Memory dtype**: Using `float16` instead of `float32` (50% reduction)
2. **Missing cleanup**: Added `gc.collect()` and `torch.cuda.empty_cache()` after each request
3. **Tensor accumulation**: Properly deletes intermediate tensors
4. **Quantization**: 4-bit quantization for 6GB VRAM compatibility

## Features
- ✅ Memory-optimized for 6GB VRAM using FP16
- ✅ Automatic memory management with gc.collect()
- ✅ Redis queue for burst handling
- ✅ Async processing to prevent timeouts
- ✅ Health monitoring dashboard at port 8081
- ✅ Unraid Community Apps compatible

## Quick Start for Unraid

1. **Install Redis** (if not already installed):
   - Search "Redis" in Community Apps
   - Install and note the IP (default: your Unraid IP)

2. **Install LM-Polygraph**:
   - Add this template URL to your Template Repositories:
     ```
     https://github.com/infinitumnihil/lm-polygraph-docker
     ```
   - Search "LM-Polygraph" in Community Apps
   - Configure:
     - Redis Host: `10.72.0.150` (or your Redis IP)
     - Redis Port: `6379`
     - GPU Device: `0` (for your GTX 1660 Ti)

3. **Configure themis-bridge**:
   ```bash
   export LM_POLYGRAPH_HOST=10.72.0.150  # Your Unraid IP
   export LM_POLYGRAPH_PORT=8080
   ```

## API Usage

The service maintains compatibility with the original VM 190 API:

```bash
# Submit text for uncertainty scoring
curl -X POST http://10.72.0.150:8080/api/polygraph \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Your text to analyze for uncertainty...",
    "context": {"source": "themis-bridge"}
  }'

# Response (if processed immediately):
{
  "confidence": 0.85,
  "uncertainty": 0.15,
  "entropy": 2.34,
  "model": "falcon-7b-orca",
  "timestamp": "2025-09-29T03:30:00Z"
}

# Response (if queued):
{
  "request_id": "1234567890",
  "status": "queued",
  "queue_position": 3,
  "check_url": "/api/polygraph/result/1234567890"
}
```

## Memory Usage

With optimizations applied:
- **Model Loading**: ~3.5GB VRAM (4-bit quantized)
- **Peak During Inference**: ~4.5GB VRAM
- **Idle**: ~3.5GB VRAM
- **System RAM**: ~2GB

Compare to VM 190 issue:
- **Before**: 4GB → 60GB+ (catastrophic leak)
- **After**: Stable at 3.5-4.5GB

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| REDIS_HOST | localhost | Redis server IP (10.72.0.150 for your setup) |
| REDIS_PORT | 6379 | Redis port |
| MODEL_DTYPE | float16 | Model precision (float16 for 6GB VRAM) |
| MODEL_QUANTIZATION | 4bit | Quantization (4bit for 6GB, 8bit for 8GB+) |
| MAX_BATCH_SIZE | 1 | Process one request at a time |
| REDIS_TTL | 300 | Seconds before results expire |
| REDIS_MAX_QUEUE | 1000 | Maximum queued requests |

## Building from Source

```bash
git clone https://github.com/infinitumnihil/lm-polygraph-docker
cd lm-polygraph-docker
./build.sh
```

## Monitoring

- **Dashboard**: http://10.72.0.150:8081
- **Health Check**: http://10.72.0.150:8080/health

## Troubleshooting

**Out of Memory Errors**:
- Ensure MODEL_QUANTIZATION=4bit
- Check no other GPU processes are running
- Restart container to clear memory

**Redis Connection Failed**:
- Verify Redis is running: `docker ps | grep redis`
- Check Redis is accessible: `redis-cli -h 10.72.0.150 ping`

**Slow Processing**:
- Normal for 4-bit quantization on GTX 1660 Ti
- Each request takes 2-5 seconds
- Queue prevents overload

## License
MIT