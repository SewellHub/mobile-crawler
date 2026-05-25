#!/bin/bash
# Mobile Game Issue Crawler — Auto Crawl & Ingest
cd /opt/mobile-crawler

echo "[$(date)] Starting mobile crawl..."
python3 crawl.py --output /opt/mobile-crawler/output/crawl_latest.json 2>&1 | tee /opt/mobile-crawler/output/crawl.log

if [ -f /opt/mobile-crawler/output/crawl_latest.json ]; then
    echo "[$(date)] Ingesting results into API..."
    curl -s -X POST http://localhost:3001/api/crawl \
        -H "Content-Type: application/json" \
        -d @/opt/mobile-crawler/output/crawl_latest.json 2>&1 | head -5
    echo "[$(date)] Mobile crawl complete"
else
    echo "[$(date)] ERROR: No output file generated"
fi
