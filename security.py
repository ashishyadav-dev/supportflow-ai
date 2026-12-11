import os
from dotenv import load_dotenv
from fastapi import HTTPException,Header

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY") or "admin123"

def verify_admin(x_api_key:str = Header(...)):
    if x_api_key!= ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid Admin API Key")

    return x_api_key