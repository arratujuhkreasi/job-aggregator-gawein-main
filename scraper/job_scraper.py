"""
Job Aggregator - Job Scraper
Scrapes job listings and processes with Gemini AI
"""
import os
import sys
import json
import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from typing import Dict, List, Optional, Any
from dotenv import load_dotenv
import logging
import google.generativeai as genai

# Add backend directory to path so we can import models/database
# This handles both running as script and running from backend
current_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.join(current_dir, '..', 'backend')
if backend_dir not in sys.path:
    sys.path.append(backend_dir)

try:
    from database import SessionLocal
    import models
    # Initialize DB tables
    models.init_db()
except ImportError as e:
    print(f"Error imports backend modules: {e}")
    print(f"Current path: {sys.path}")
    # Don't exit here if imported as module, let it fail louder later if needed
    # But for a script it's fatal.

# Configure Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Load environment variables
load_dotenv()

# Configure Gemini API
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)


class JobScraper:
    """
    Scraper untuk mengambil lowongan kerja dari WeWorkRemotely dan menyimpan ke SQLite
    """
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        self.db = SessionLocal()
        
        # Initialize Gemini model
        if GEMINI_API_KEY:
            self.model = genai.GenerativeModel('gemini-pro')
        else:
            self.model = None
            logging.warning("GEMINI_API_KEY not set. AI cleaning disabled.")
    
    def __del__(self):
        if hasattr(self, 'db'):
            self.db.close()
    
    def scrape_weworkremotely(self) -> List[Dict]:
        """
        Scrape jobs from WeWorkRemotely RSS feed
        """
        RSS_URL = "https://weworkremotely.com/categories/remote-programming-jobs.rss"
        logging.info(f"Fetching jobs from {RSS_URL}...")
        
        try:
            response = self.session.get(RSS_URL)
            response.raise_for_status()
            
            # Parse XML
            soup = BeautifulSoup(response.content, 'xml')
            items = soup.find_all('item')
            
            jobs = []
            for item in items:
                title_text = item.title.text if item.title else "No Title"
                link = item.link.text if item.link else ""
                description = item.description.text if item.description else ""
                
                # WeWorkRemotely titles are often "Company: Position"
                company = "We Work Remotely"
                title = title_text
                
                if ":" in title_text:
                    parts = title_text.split(":")
                    if len(parts) > 1:
                        company = parts[0].strip()
                        title = ":".join(parts[1:]).strip()
                
                job = {
                    "title": title,
                    "company": company,
                    "location": "Remote", 
                    "description": description,
                    "apply_url": link,
                    "source": "WeWorkRemotely",
                    # RSS pubDate format: Fri, 17 Jan 2025 14:32:00 +0000
                    # For simplicity we use now() or let AI extract, 
                    # but here we just pass essential data
                }
                jobs.append(job)
                
            logging.info(f"Found {len(jobs)} jobs from RSS.")
            return jobs
            
        except Exception as e:
            logging.error(f"Error scraping WeWorkRemotely: {e}")
            return []
    
    def clean_with_ai(self, job_description: str) -> Dict[str, Any]:
        """
        Use Gemini AI to extract structured data from job description
        """
        if not self.model:
            return {
                "skills": ["Remote"],
                "experience_level": "Mid",
                "is_remote": True,
                "salary_min": None,
                "salary_max": None
            }
        
        prompt = f"""
Analyze the following job description and extract structured information.
Return ONLY a valid JSON object with these exact fields:
- "skills": an array of technical skills mentioned (programming languages, frameworks, tools)
- "experience_level": one of "Junior", "Mid", "Senior"
- "is_remote": true if remote work is mentioned, false otherwise
- "salary_min": integer (monthly in IDR) or null if not found (convert if in USD, assume 1 USD = 15000 IDR)
- "salary_max": integer (monthly in IDR) or null if not found

Job Description:
{job_description[:2000]} 

Return ONLY the JSON object, no other text.
"""
        try:
            response = self.model.generate_content(prompt)
            result_text = response.text.strip()
            
            # Clean up response 
            if result_text.startswith("```json"):
                result_text = result_text[7:]
            if result_text.startswith("```"):
                result_text = result_text[3:]
            if result_text.endswith("```"):
                result_text = result_text[:-3]
            
            result = json.loads(result_text.strip())
            return {
                "skills": result.get("skills", []),
                "experience_level": result.get("experience_level", "Mid"),
                "is_remote": bool(result.get("is_remote", False)),
                "salary_min": result.get("salary_min"),
                "salary_max": result.get("salary_max")
            }
        except Exception as e:
            logging.error(f"Error calling Gemini API: {e}")
            return {
                "skills": ["Remote"],
                "experience_level": "Mid",
                "is_remote": True
            }
    
    def save_to_db(self, jobs: List[Dict]):
        """
        Save processed jobs to SQLite database
        """
        count = 0
        for job_data in jobs:
            try:
                # Check if job already exists (by link)
                existing = self.db.query(models.Job).filter(models.Job.apply_url == job_data["apply_url"]).first()
                
                if existing:
                    continue
                    
                # Process AI
                logging.info(f"Processing AI for: {job_data['title']}")
                ai_data = self.clean_with_ai(job_data['description'])
                
                # Rate limit
                if self.model: time.sleep(2)

                new_job = models.Job(
                    title=job_data["title"],
                    company=job_data["company"],
                    location=job_data["location"],
                    description=job_data["description"][:1000], # Store truncated for now if too long
                    apply_url=job_data["apply_url"],
                    source=job_data["source"],
                    salary_min=ai_data.get("salary_min"),
                    salary_max=ai_data.get("salary_max"),
                    skills=ai_data.get("skills"),
                    experience_level=ai_data.get("experience_level"),
                    is_remote=ai_data.get("is_remote", True),
                    created_at=datetime.utcnow()
                )
                
                self.db.add(new_job)
                count += 1
                
            except Exception as e:
                logging.error(f"Error saving job {job_data.get('title')}: {e}")
                self.db.rollback()
                continue
            
        try:
            self.db.commit()
            logging.info(f"Successfully saved {count} new jobs to database.")
        except Exception as e:
            self.db.rollback()
            logging.error(f"Error committing to DB: {e}")

    def run(self):
        """
        Main execution flow
        """
        logging.info("Starting Job Scraper...")
        
        # 1. Scrape
        raw_jobs = self.scrape_weworkremotely()
        
        # 2. Save (AI processing is inside save_to_db loop now to handle one by one)
        if raw_jobs:
            self.save_to_db(raw_jobs)
        
        logging.info("Scraping finished.")


if __name__ == "__main__":
    scraper = JobScraper()
    scraper.run()
