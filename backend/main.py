"""
Job Aggregator API - Main Application
FastAPI server for serving job listings
"""
from fastapi import FastAPI, HTTPException, Query, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel
from datetime import datetime
from contextlib import asynccontextmanager
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import sys
import os

# Add scraper to path to allow import
scraper_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scraper')
if scraper_path not in sys.path:
    sys.path.append(scraper_path)

from job_scraper import JobScraper

# Initialize APScheduler
scheduler = AsyncIOScheduler()

# Import local modules
# Note: config.py is assumed to exist in the same directory
try:
    from config import API_CONFIG, CORS_ORIGINS
except ImportError:
    # Fallback config if file missing
    API_CONFIG = {
        "title": "Job Aggregator API",
        "description": "API for Job Aggregator",
        "version": "1.0.0"
    }
    CORS_ORIGINS = ["*"]

from database import engine, get_db
import models

# Initialize Database Tables
models.init_db()

# Initialize FastAPI app
app = FastAPI(
    title=API_CONFIG["title"],
    description=API_CONFIG["description"],
    version=API_CONFIG["version"],
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Pydantic Models for API Response
class JobResponse(BaseModel):
    id: int
    title: str
    company: str
    location: str
    description: str
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    apply_url: str
    created_at: Optional[datetime]
    skills: Optional[List[str]] = []
    experience_level: Optional[str] = None
    is_remote: bool = False
    
    class Config:
        from_attributes = True


class JobListResponse(BaseModel):
    jobs: List[JobResponse]
    total: int
    page: int
    per_page: int


# API Endpoints
@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "message": "Job Aggregator API is running",
        "version": API_CONFIG["version"],
    }


@app.get("/health")
async def health_check(db: Session = Depends(get_db)):
    """Detailed health check"""
    try:
        # Try to execute a simple query to check DB connection
        db.execute("SELECT 1")
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "database": db_status,
    }


@app.get("/jobs", response_model=JobListResponse)
async def get_jobs(
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(10, ge=1, le=100, description="Items per page"),
    keyword: Optional[str] = Query(None, description="Search keyword"),
    location: Optional[str] = Query(None, description="Filter by location"),
    min_salary: Optional[int] = Query(None, description="Minimum salary filter"),
    db: Session = Depends(get_db)
):
    """
    Get list of job postings with optional filters
    """
    # Start query
    query = db.query(models.Job)
    
    # Apply filters
    if keyword:
        keyword_lower = f"%{keyword.lower()}%"
        query = query.filter(
            (models.Job.title.ilike(keyword_lower)) | 
            (models.Job.description.ilike(keyword_lower))
        )
    
    if location:
        location_lower = f"%{location.lower()}%"
        query = query.filter(models.Job.location.ilike(location_lower))
    
    if min_salary:
        query = query.filter(models.Job.salary_min >= min_salary)
    
    # Get total count before pagination
    total = query.count()
    
    # Apply pagination
    offset = (page - 1) * per_page
    jobs = query.order_by(models.Job.created_at.desc()).offset(offset).limit(per_page).all()
    
    return JobListResponse(
        jobs=[JobResponse.model_validate(job) for job in jobs],
        total=total,
        page=page,
        per_page=per_page,
    )


@app.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job_by_id(job_id: int, db: Session = Depends(get_db)):
    """Get a specific job by ID"""
    job = db.query(models.Job).filter(models.Job.id == job_id).first()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
        
    return JobResponse.model_validate(job)


if __name__ == "__main__":
    import uvicorn
    # Bind to 0.0.0.0 is crucial for external access (Android Emulator/Physical Device)
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
