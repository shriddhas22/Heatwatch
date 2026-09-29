"""Main FastAPI application."""
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from datetime import datetime
from app.config import settings
from app.db import init_db, SessionLocal

# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="Heatwave Intelligence, Early Warning and Social Media Analytics Platform",
    version="1.0.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for local development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    """Initialize database on app startup."""
    init_db()
    print("✓ Database initialized")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": "1.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "demo_mode": True,
        "simulated_data": True,
    }


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "HeatWatch India API",
        "docs": "/docs",
        "openapi": "/openapi.json",
    }


# Import and include routers (will be created in next phase)
# from app.api import auth, stations, forecasts, social, advisory

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
