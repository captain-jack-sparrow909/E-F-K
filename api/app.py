import asyncio
import hashlib
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

import aiosqlite
import redis.asyncio as redis
from fastapi import FastAPI, HTTPException, Header, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from prometheus_client import Counter, Gauge, generate_latest, CONTENT_TYPE_LATEST

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format='{"time": "%(asctime)s", "level": "%(levelname)s", "message": "%(message)s", "correlation_id": "%(correlation_id)s"}'
)
logger = logging.getLogger(__name__)

# Metrics
notes_created_total = Counter('notes_created_total', 'Total number of notes created')
rate_limit_hits_total = Counter('rate_limit_hits_total', 'Total number of rate limit hits')
ws_connections_current = Gauge('ws_connections_current', 'Current WebSocket connections')

# Configuration
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")
DB_PATH = os.getenv("DB_PATH", "/data/notes.db")
RATE_LIMIT_MAX = 5
RATE_LIMIT_WINDOW = 60  # seconds

# Global state
redis_client: Optional[redis.Redis] = None
db_conn: Optional[aiosqlite.Connection] = None
pubsub_task: Optional[asyncio.Task] = None
websocket_clients: List[WebSocket] = []
sse_queues: List[asyncio.Queue] = []


class Note(BaseModel):
    text: str


class NoteResponse(BaseModel):
    id: int
    text: str
    version: int
    created_at: str


async def init_db():
    """Initialize SQLite database with required tables."""
    global db_conn
    db_conn = await aiosqlite.connect(DB_PATH)
    db_conn.row_factory = aiosqlite.Row

    await db_conn.execute("""
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            version INTEGER NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            idempotency_key TEXT NOT NULL
        )
    """)

    await db_conn.execute("""
        CREATE TABLE IF NOT EXISTS idempotency_store (
            key TEXT PRIMARY KEY,
            note_id INTEGER NOT NULL,
            response_data TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    await db_conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_notes_version ON notes(version)
    """)

    await db_conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_notes_idempotency_key ON notes(idempotency_key)
    """)

    await db_conn.commit()
    logger.info("Database initialized", extra={"correlation_id": "system"})


async def init_redis():
    """Initialize Redis connection."""
    global redis_client
    redis_client = await redis.from_url(REDIS_URL, decode_responses=True)
    logger.info("Redis connected", extra={"correlation_id": "system"})


async def pubsub_listener():
    """Background task to listen for Redis pub/sub messages and broadcast to clients."""
    global redis_client
    pubsub = redis_client.pubsub()
    await pubsub.subscribe("notes:created")

    logger.info("PubSub listener started", extra={"correlation_id": "system"})

    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                note_data = json.loads(message["data"])
                logger.info(f"Received pubsub message: {note_data}", extra={"correlation_id": "pubsub"})

                # Broadcast to WebSocket clients
                dead_ws = []
                for ws in websocket_clients:
                    try:
                        await ws.send_json(note_data)
                    except Exception as e:
                        logger.error(f"Failed to send to WebSocket: {e}", extra={"correlation_id": "pubsub"})
                        dead_ws.append(ws)

                for ws in dead_ws:
                    websocket_clients.remove(ws)

                # Broadcast to SSE clients
                for queue in sse_queues:
                    try:
                        await queue.put(note_data)
                    except Exception as e:
                        logger.error(f"Failed to queue SSE message: {e}", extra={"correlation_id": "pubsub"})
    except asyncio.CancelledError:
        logger.info("PubSub listener cancelled", extra={"correlation_id": "system"})
        await pubsub.unsubscribe("notes:created")
        await pubsub.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown."""
    global pubsub_task

    # Startup
    await init_db()
    await init_redis()
    pubsub_task = asyncio.create_task(pubsub_listener())

    yield

    # Shutdown
    if pubsub_task:
        pubsub_task.cancel()
        try:
            await pubsub_task
        except asyncio.CancelledError:
            pass

    if redis_client:
        await redis_client.close()

    if db_conn:
        await db_conn.close()


app = FastAPI(lifespan=lifespan)


async def check_rate_limit(client_ip: str, correlation_id: str) -> bool:
    """Check if client has exceeded rate limit."""
    key = f"rate_limit:{client_ip}"
    current = await redis_client.get(key)

    if current is None:
        await redis_client.setex(key, RATE_LIMIT_WINDOW, 1)
        return True

    if int(current) >= RATE_LIMIT_MAX:
        rate_limit_hits_total.inc()
        logger.warning(f"Rate limit exceeded for {client_ip}", extra={"correlation_id": correlation_id})
        return False

    await redis_client.incr(key)
    return True


async def get_or_create_note(text: str, idempotency_key: str, correlation_id: str) -> tuple[Dict[str, Any], int]:
    """
    Get existing note by idempotency key or create new one.
    Returns (response_dict, status_code).
    """
    # Check Redis cache first
    cache_key = f"idempotency:{idempotency_key}"
    cached = await redis_client.get(cache_key)

    if cached:
        logger.info(f"Idempotency key found in cache: {idempotency_key}", extra={"correlation_id": correlation_id})
        return json.loads(cached), 200

    # Check database
    cursor = await db_conn.execute(
        "SELECT * FROM idempotency_store WHERE key = ?",
        (idempotency_key,)
    )
    row = await cursor.fetchone()

    if row:
        logger.info(f"Idempotency key found in DB: {idempotency_key}", extra={"correlation_id": correlation_id})
        response_data = json.loads(row["response_data"])
        # Refresh cache
        await redis_client.setex(cache_key, 86400, json.dumps(response_data))
        return response_data, 200

    # Create new note
    try:
        # Get next version atomically from Redis
        version = await redis_client.incr("note:version")

        created_at = datetime.now(timezone.utc).isoformat()

        cursor = await db_conn.execute(
            "INSERT INTO notes (text, version, created_at, idempotency_key) VALUES (?, ?, ?, ?)",
            (text, version, created_at, idempotency_key)
        )
        await db_conn.commit()

        note_id = cursor.lastrowid

        response_data = {
            "id": note_id,
            "text": text,
            "version": version,
            "created_at": created_at
        }

        # Store in idempotency store
        try:
            await db_conn.execute(
                "INSERT INTO idempotency_store (key, note_id, response_data, created_at) VALUES (?, ?, ?, ?)",
                (idempotency_key, note_id, json.dumps(response_data), created_at)
            )
            await db_conn.commit()
        except Exception:
            # Race condition: another request created this already
            # Rollback and fetch from database
            await db_conn.rollback()
            cursor = await db_conn.execute(
                "SELECT * FROM idempotency_store WHERE key = ?",
                (idempotency_key,)
            )
            row = await cursor.fetchone()
            if row:
                response_data = json.loads(row["response_data"])
                await redis_client.setex(cache_key, 86400, json.dumps(response_data))
                return response_data, 200

        # Cache in Redis (24h TTL)
        await redis_client.setex(cache_key, 86400, json.dumps(response_data))

        # Publish to Redis for other replicas
        await redis_client.publish("notes:created", json.dumps(response_data))

        notes_created_total.inc()
        logger.info(f"Note created: id={note_id}, version={version}", extra={"correlation_id": correlation_id})

        return response_data, 201
    except Exception as e:
        # Race condition at note creation level
        await db_conn.rollback()
        logger.error(f"Error creating note: {e}", extra={"correlation_id": correlation_id})
        # Try to fetch from database one more time
        cursor = await db_conn.execute(
            "SELECT * FROM idempotency_store WHERE key = ?",
            (idempotency_key,)
        )
        row = await cursor.fetchone()
        if row:
            response_data = json.loads(row["response_data"])
            await redis_client.setex(cache_key, 86400, json.dumps(response_data))
            return response_data, 200
        raise


@app.post("/notes", response_model=NoteResponse)
async def create_note(
    note: Note,
    request: Request,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key")
):
    """Create a new note with idempotency and rate limiting."""
    correlation_id = idempotency_key or "unknown"

    if not idempotency_key:
        logger.error("Missing Idempotency-Key header", extra={"correlation_id": correlation_id})
        raise HTTPException(status_code=400, detail="Idempotency-Key header is required")

    # Get client IP
    client_ip = request.headers.get("X-Real-IP") or request.headers.get("X-Forwarded-For") or request.client.host

    # Check rate limit
    if not await check_rate_limit(client_ip, correlation_id):
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded"},
            headers={"Retry-After": str(RATE_LIMIT_WINDOW)}
        )

    # Get or create note
    response_data, status_code = await get_or_create_note(note.text, idempotency_key, correlation_id)

    return JSONResponse(content=response_data, status_code=status_code)


@app.get("/notes")
async def get_notes(
    since_version: int = 0,
    limit: int = 100,
    request: Request = None
):
    """Get notes since a given version with ETag support."""
    cursor = await db_conn.execute(
        "SELECT id, text, version, created_at FROM notes WHERE version > ? ORDER BY version ASC LIMIT ?",
        (since_version, limit)
    )
    rows = await cursor.fetchall()

    notes = [
        {
            "id": row["id"],
            "text": row["text"],
            "version": row["version"],
            "created_at": row["created_at"]
        }
        for row in rows
    ]

    # Generate ETag (weak) based on latest version and count
    if notes:
        latest_version = notes[-1]["version"]
        etag = f'W/"{latest_version}-{len(notes)}"'
    else:
        etag = f'W/"0-0"'

    # Check If-None-Match
    if_none_match = request.headers.get("If-None-Match")
    if if_none_match == etag:
        return JSONResponse(status_code=304, content=None, headers={"ETag": etag})

    return JSONResponse(
        content={"notes": notes, "count": len(notes)},
        headers={"ETag": etag}
    )


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time note updates."""
    await websocket.accept()
    websocket_clients.append(websocket)
    ws_connections_current.inc()

    logger.info(f"WebSocket connected. Total connections: {len(websocket_clients)}", extra={"correlation_id": "ws"})

    try:
        while True:
            # Keep connection alive, listen for client messages (though we don't expect any)
            await websocket.receive_text()
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected", extra={"correlation_id": "ws"})
    except Exception as e:
        logger.error(f"WebSocket error: {e}", extra={"correlation_id": "ws"})
    finally:
        if websocket in websocket_clients:
            websocket_clients.remove(websocket)
        ws_connections_current.dec()


@app.get("/stream")
async def sse_endpoint(request: Request):
    """Server-Sent Events endpoint for real-time note updates."""
    queue = asyncio.Queue()
    sse_queues.append(queue)

    logger.info(f"SSE connected. Total connections: {len(sse_queues)}", extra={"correlation_id": "sse"})

    async def event_generator():
        try:
            while True:
                # Wait for new note from pubsub
                note_data = await queue.get()
                yield f"data: {json.dumps(note_data)}\n\n"
        except asyncio.CancelledError:
            logger.info("SSE connection cancelled", extra={"correlation_id": "sse"})
        finally:
            if queue in sse_queues:
                sse_queues.remove(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # Disable nginx buffering
        }
    )


@app.get("/healthz")
async def health_check():
    """Health check endpoint."""
    try:
        # Check Redis
        await redis_client.ping()

        # Check DB
        cursor = await db_conn.execute("SELECT 1")
        await cursor.fetchone()

        return {"status": "healthy", "redis": "ok", "database": "ok"}
    except Exception as e:
        logger.error(f"Health check failed: {e}", extra={"correlation_id": "health"})
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "error": str(e)}
        )


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# Import Response for metrics endpoint
from fastapi.responses import Response
