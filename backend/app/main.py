from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.db import engine, Base
from app.routers import readings, alerts, health, settings as settings_router, predictions, sim, control
from app.ws import manager
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="EV Battery Fire Early-Warning System API",
    description="Backend for EV battery monitoring dashboard",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(readings.router)
app.include_router(alerts.router)
app.include_router(health.router)
app.include_router(settings_router.router)
app.include_router(predictions.router)
app.include_router(sim.router)
app.include_router(control.router)


@app.on_event("startup")
async def startup_event():
    """Create database tables on startup and launch background simulator."""
    logger.info("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created successfully")

    # Start background simulator
    from app.simulator import start_embedded_simulator
    start_embedded_simulator()


@app.on_event("shutdown")
async def shutdown_event():
    """Stop background simulator on shutdown."""
    logger.info("Stopping embedded simulator...")
    from app.simulator import stop_embedded_simulator
    stop_embedded_simulator()
    logger.info("Embedded simulator stopped.")


@app.get("/")
def root():
    """Root endpoint."""
    return {
        "message": "EV Battery Fire Early-Warning System API",
        "status": "running",
        "docs": "/docs"
    }


@app.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for live updates."""
    await manager.connect(websocket)
    try:
        while True:
            # Keep connection alive, server pushes data via manager.broadcast()
            data = await websocket.receive_text()
            # Client can send ping/keepalive if needed
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
