
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import router
from backend.database.connection import Base, engine
from backend.database import models

app = FastAPI(
    title="AI Agent Activity Logger",
    description="Multi-Agent AI Execution Backend",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
     ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event():
    """Create database tables when the application starts."""
    Base.metadata.create_all(bind=engine)


@app.get("/")
def home():
    return {
        "message": "AI Agent Activity Logger Backend",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


app.include_router(router)
