#!/usr/bin/env python3
"""
Helper script to create credentials in the database
"""
import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
from app import Credential, Base

load_dotenv()

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///auth_proxy.db')

def create_credential(tenant_id: str, api_key: str):
    """Create a new credential in the database"""
    engine = create_engine(DATABASE_URL)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    
    try:
        # Check if credential already exists
        existing = db.query(Credential).filter(Credential.tenant_id == tenant_id).first()
        if existing:
            print(f"Error: Credential for tenant_id '{tenant_id}' already exists")
            sys.exit(1)
        
        credential = Credential(tenant_id=tenant_id, api_key=api_key, is_active=True)
        db.add(credential)
        db.commit()
        print(f"✓ Credential created successfully")
        print(f"  Tenant ID: {tenant_id}")
        print(f"  API Key: {api_key[:4]}...")
    except Exception as e:
        db.rollback()
        print(f"Error creating credential: {e}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == '__main__':
    if len(sys.argv) != 3:
        print("Usage: python create_credential.py <tenant_id> <api_key>")
        sys.exit(1)
    
    tenant_id = sys.argv[1]
    api_key = sys.argv[2]
    create_credential(tenant_id, api_key)
