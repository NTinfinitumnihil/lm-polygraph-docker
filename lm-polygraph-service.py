#!/usr/bin/env python3
"""
LM-Polygraph Service with Redis Queue
Memory-optimized for 6GB VRAM (GTX 1660 Ti)
"""
import os
import gc
import json
import time
import torch
import redis
import logging
from flask import Flask, request, jsonify
from datetime import datetime, timezone
from threading import Thread
from queue import Queue
import traceback

from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

# Configure logging
logging.basicConfig(level=logging.INFO,
                   format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Configuration from environment
CONFIG = {
    'redis_host': os.getenv('REDIS_HOST', 'localhost'),
    'redis_port': int(os.getenv('REDIS_PORT', 6379)),
    'redis_max_queue': int(os.getenv('REDIS_MAX_QUEUE', 1000)),
    'redis_ttl': int(os.getenv('REDIS_TTL', 300)),
    'model_dtype': os.getenv('MODEL_DTYPE', 'float16'),
    'model_name': os.getenv('MODEL_NAME', 'falcon-7b-orca'),
    'model_quantization': os.getenv('MODEL_QUANTIZATION', '4bit'),
    'max_batch_size': int(os.getenv('MAX_BATCH_SIZE', 1)),
    'worker_threads': int(os.getenv('WORKER_THREADS', 1)),
    'request_timeout': int(os.getenv('REQUEST_TIMEOUT', 30))
}

# Global variables
model = None
tokenizer = None
redis_client = None
stats = {
    'requests_received': 0,
    'requests_processed': 0,
    'requests_failed': 0,
    'avg_processing_time': 0,
    'memory_used_gb': 0,
    'queue_size': 0
}

def get_memory_usage():
    """Get current GPU memory usage"""
    if torch.cuda.is_available():
        memory_allocated = torch.cuda.memory_allocated() / 1024**3
        memory_reserved = torch.cuda.memory_reserved() / 1024**3
        return memory_allocated, memory_reserved
    return 0, 0

def init_redis():
    """Initialize Redis connection"""
    global redis_client
    try:
        redis_client = redis.Redis(
            host=CONFIG['redis_host'],
            port=CONFIG['redis_port'],
            decode_responses=True
        )
        redis_client.ping()
        logger.info(f"✅ Redis connected at {CONFIG['redis_host']}:{CONFIG['redis_port']}")
        return True
    except Exception as e:
        logger.error(f"❌ Redis connection failed: {e}")
        return False

def load_model():
    """Load model with memory optimizations"""
    global model, tokenizer

    model_path = f"/models/{CONFIG['model_name']}"

    # Quantization config for 6GB VRAM
    if CONFIG['model_quantization'] == '4bit':
        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
            bnb_4bit_quant_type="nf4"
        )
    elif CONFIG['model_quantization'] == '8bit':
        quantization_config = BitsAndBytesConfig(
            load_in_8bit=True,
            bnb_8bit_compute_dtype=torch.float16
        )
    else:
        quantization_config = None

    try:
        logger.info(f"Loading model {CONFIG['model_name']} with {CONFIG['model_quantization']} quantization...")

        # Load tokenizer
        tokenizer = AutoTokenizer.from_pretrained(
            model_path,
            trust_remote_code=True
        )

        # Determine dtype
        dtype = torch.float16 if CONFIG['model_dtype'] == 'float16' else torch.float32

        # Load model with optimizations
        model = AutoModelForCausalLM.from_pretrained(
            model_path,
            torch_dtype=dtype,
            quantization_config=quantization_config,
            device_map="auto",
            trust_remote_code=True,
            low_cpu_mem_usage=True  # Critical for memory efficiency
        )

        model.eval()

        # Clear cache after loading
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        gc.collect()

        mem_alloc, mem_reserved = get_memory_usage()
        logger.info(f"✅ Model loaded - Memory: {mem_alloc:.2f}GB allocated, {mem_reserved:.2f}GB reserved")
        return True

    except Exception as e:
        logger.error(f"❌ Model loading failed: {e}")
        return False

def calculate_uncertainty(text, request_id=None):
    """Calculate uncertainty scores with memory management"""
    try:
        # Tokenize
        inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=512)
        inputs = {k: v.cuda() if torch.cuda.is_available() else v for k, v in inputs.items()}

        with torch.no_grad():
            # Get model outputs
            outputs = model(**inputs, output_hidden_states=True)
            logits = outputs.logits

            # Calculate uncertainty metrics
            probs = torch.softmax(logits, dim=-1)
            entropy = -torch.sum(probs * torch.log(probs + 1e-9), dim=-1)
            max_prob = torch.max(probs, dim=-1)[0]

            # Extract metrics (move to CPU immediately)
            avg_entropy = float(entropy.mean().cpu())
            max_confidence = float(max_prob.max().cpu())
            min_confidence = float(max_prob.min().cpu())
            avg_confidence = float(max_prob.mean().cpu())

            # Calculate uncertainty score (0-1, higher = more uncertain)
            uncertainty_score = 1.0 - avg_confidence

            # Clean up tensors IMMEDIATELY
            del outputs, logits, probs, entropy, max_prob, inputs

            # Force garbage collection every request (critical for 6GB VRAM)
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            gc.collect()

            return {
                'confidence': avg_confidence,
                'uncertainty': uncertainty_score,
                'entropy': avg_entropy,
                'max_confidence': max_confidence,
                'min_confidence': min_confidence,
                'model': CONFIG['model_name'],
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'request_id': request_id
            }

    except Exception as e:
        logger.error(f"Uncertainty calculation failed: {e}")
        # Emergency cleanup on error
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        gc.collect()
        raise

def process_queue():
    """Worker thread to process Redis queue"""
    while True:
        try:
            # Get next item from queue (blocking pop)
            item = redis_client.blpop(['lm_polygraph_queue'], timeout=1)

            if item:
                _, data_str = item
                data = json.loads(data_str)
                request_id = data.get('request_id')
                text = data.get('text')

                logger.info(f"Processing request {request_id}")
                start_time = time.time()

                # Calculate uncertainty
                result = calculate_uncertainty(text, request_id)

                # Store result in Redis with TTL
                redis_client.setex(
                    f'lm_polygraph_result:{request_id}',
                    CONFIG['redis_ttl'],
                    json.dumps(result)
                )

                # Update stats
                processing_time = time.time() - start_time
                stats['requests_processed'] += 1
                stats['avg_processing_time'] = (stats['avg_processing_time'] + processing_time) / 2

                logger.info(f"✅ Request {request_id} processed in {processing_time:.2f}s")

        except Exception as e:
            logger.error(f"Queue processing error: {e}")
            stats['requests_failed'] += 1
            time.sleep(1)

@app.route('/api/polygraph', methods=['POST'])
def api_polygraph():
    """API endpoint - queues request and returns immediately"""
    try:
        data = request.json
        text = data.get('text', '')
        context = data.get('context', {})

        if not text or len(text) < 50:
            return jsonify({'error': 'Text too short (min 50 chars)'}), 400

        # Generate request ID
        request_id = f"{int(time.time() * 1000000)}"

        # Check queue size
        queue_size = redis_client.llen('lm_polygraph_queue')
        if queue_size >= CONFIG['redis_max_queue']:
            return jsonify({'error': 'Queue full, try again later'}), 503

        # Queue request
        queue_data = {
            'request_id': request_id,
            'text': text,
            'context': context,
            'timestamp': datetime.now(timezone.utc).isoformat()
        }

        redis_client.rpush('lm_polygraph_queue', json.dumps(queue_data))
        stats['requests_received'] += 1

        # Return immediately with request ID
        return jsonify({
            'request_id': request_id,
            'status': 'queued',
            'queue_position': queue_size + 1,
            'check_url': f'/api/polygraph/result/{request_id}'
        }), 202

    except Exception as e:
        logger.error(f"API error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/polygraph/result/<request_id>', methods=['GET'])
def get_result(request_id):
    """Check result of queued request"""
    try:
        result = redis_client.get(f'lm_polygraph_result:{request_id}')

        if result:
            return jsonify(json.loads(result)), 200
        else:
            # Check if still in queue
            queue_items = redis_client.lrange('lm_polygraph_queue', 0, -1)
            in_queue = any(request_id in item for item in queue_items)

            if in_queue:
                return jsonify({'status': 'processing'}), 202
            else:
                return jsonify({'error': 'Result not found or expired'}), 404

    except Exception as e:
        logger.error(f"Result check error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    mem_alloc, mem_reserved = get_memory_usage()
    stats['memory_used_gb'] = mem_alloc
    stats['queue_size'] = redis_client.llen('lm_polygraph_queue') if redis_client else 0

    return jsonify({
        'status': 'healthy' if model and redis_client else 'degraded',
        'stats': stats,
        'config': CONFIG
    })

@app.route('/', methods=['GET'])
def dashboard():
    """Simple dashboard"""
    mem_alloc, mem_reserved = get_memory_usage()
    queue_size = redis_client.llen('lm_polygraph_queue') if redis_client else 0

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>LM-Polygraph Status</title>
        <meta http-equiv="refresh" content="5">
    </head>
    <body style="font-family: monospace; padding: 20px;">
        <h1>🔍 LM-Polygraph Service</h1>
        <h2>Status: {'✅ Healthy' if model and redis_client else '⚠️ Degraded'}</h2>

        <h3>📊 Stats</h3>
        <ul>
            <li>Queue Size: {queue_size}</li>
            <li>Requests Received: {stats['requests_received']}</li>
            <li>Requests Processed: {stats['requests_processed']}</li>
            <li>Requests Failed: {stats['requests_failed']}</li>
            <li>Avg Processing Time: {stats['avg_processing_time']:.2f}s</li>
        </ul>

        <h3>💾 Memory</h3>
        <ul>
            <li>GPU Memory Allocated: {mem_alloc:.2f} GB</li>
            <li>GPU Memory Reserved: {mem_reserved:.2f} GB</li>
            <li>Model: {CONFIG['model_name']}</li>
            <li>Quantization: {CONFIG['model_quantization']}</li>
        </ul>

        <h3>⚙️ Configuration</h3>
        <ul>
            <li>Redis: {CONFIG['redis_host']}:{CONFIG['redis_port']}</li>
            <li>Max Queue: {CONFIG['redis_max_queue']}</li>
            <li>TTL: {CONFIG['redis_ttl']}s</li>
            <li>Worker Threads: {CONFIG['worker_threads']}</li>
        </ul>
    </body>
    </html>
    """
    return html

if __name__ == '__main__':
    # Initialize Redis
    if not init_redis():
        logger.error("Failed to initialize Redis, exiting")
        exit(1)

    # Load model
    if not load_model():
        logger.error("Failed to load model, exiting")
        exit(1)

    # Start worker threads
    for i in range(CONFIG['worker_threads']):
        thread = Thread(target=process_queue, daemon=True)
        thread.start()
        logger.info(f"Started worker thread {i+1}")

    # Start Flask
    app.run(host='0.0.0.0', port=8080, debug=False)