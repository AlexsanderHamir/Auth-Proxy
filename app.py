import os
from flask import Flask, request, jsonify, Response
from sqlalchemy import create_engine, Column, String, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
import requests

load_dotenv()

app = Flask(__name__)

# Database configuration
DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///auth_proxy.db')
TARGET_URL = os.getenv('TARGET_URL', 'http://localhost:8080')
PORT = int(os.getenv('PORT', 3000))

# Database setup
engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Credential(Base):
    __tablename__ = 'credentials'
    
    tenant_id = Column(String, primary_key=True, index=True)
    api_key = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)


# Create tables
Base.metadata.create_all(bind=engine)


def validate_credentials(tenant_id: str, api_key: str) -> bool:
    """Validate credentials against database"""
    db = SessionLocal()
    try:
        credential = db.query(Credential).filter(
            Credential.tenant_id == tenant_id,
            Credential.api_key == api_key,
            Credential.is_active == True
        ).first()
        return credential is not None
    finally:
        db.close()


@app.before_request
def authenticate_request():
    """Authentication middleware"""
    # Skip authentication for health check and management endpoints
    if request.path in ['/health', '/credentials']:
        return None
    
    tenant_id = request.headers.get('X-Scope-OrgID')
    api_key = request.headers.get('apikey')
    
    if not tenant_id or not api_key:
        return jsonify({
            'error': 'Unauthorized',
            'message': 'Missing required headers: X-Scope-OrgID and apikey'
        }), 401
    
    if not validate_credentials(tenant_id, api_key):
        return jsonify({
            'error': 'Unauthorized',
            'message': 'Invalid credentials'
        }), 401
    
    return None  # Continue to route handler


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({'status': 'ok'})


@app.route('/credentials', methods=['GET', 'POST', 'DELETE'])
def manage_credentials():
    """Manage credentials (GET: list, POST: create, DELETE: remove)"""
    db = SessionLocal()
    try:
        if request.method == 'GET':
            # List all credentials (masked API keys)
            credentials = db.query(Credential).all()
            return jsonify([
                {
                    'tenant_id': c.tenant_id,
                    'api_key': c.api_key[:4] + '...' if len(c.api_key) > 4 else '****',
                    'is_active': c.is_active
                }
                for c in credentials
            ])
        
        elif request.method == 'POST':
            # Create new credential
            data = request.get_json()
            tenant_id = data.get('tenant_id')
            api_key = data.get('api_key')
            
            if not tenant_id or not api_key:
                return jsonify({'error': 'Missing tenant_id or api_key'}), 400
            
            # Check if credential already exists
            existing = db.query(Credential).filter(Credential.tenant_id == tenant_id).first()
            if existing:
                return jsonify({'error': 'Credential already exists'}), 409
            
            credential = Credential(tenant_id=tenant_id, api_key=api_key, is_active=True)
            db.add(credential)
            db.commit()
            return jsonify({
                'message': 'Credential created',
                'tenant_id': tenant_id,
                'api_key': api_key[:4] + '...' if len(api_key) > 4 else '****'
            }), 201
        
        elif request.method == 'DELETE':
            # Delete credential
            data = request.get_json()
            tenant_id = data.get('tenant_id')
            
            if not tenant_id:
                return jsonify({'error': 'Missing tenant_id'}), 400
            
            credential = db.query(Credential).filter(Credential.tenant_id == tenant_id).first()
            if not credential:
                return jsonify({'error': 'Credential not found'}), 404
            
            db.delete(credential)
            db.commit()
            return jsonify({'message': 'Credential deleted'}), 200
    
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@app.route('/', defaults={'path': ''}, methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS'])
@app.route('/<path:path>', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS'])
def proxy_request(path: str):
    """Proxy all requests to target URL"""
    try:
        # Build target URL
        url = f"{TARGET_URL.rstrip('/')}/{path}"
        if request.query_string:
            url += f"?{request.query_string.decode()}"
        
        # Prepare headers (exclude host and connection headers)
        headers = dict(request.headers)
        headers.pop('Host', None)
        headers.pop('Connection', None)
        
        # Get request body
        data = request.get_data()
        
        # Forward request
        response = requests.request(
            method=request.method,
            url=url,
            headers=headers,
            data=data,
            allow_redirects=False,
            timeout=30
        )
        
        # Return response
        return Response(
            response.content,
            status=response.status_code,
            headers=dict(response.headers)
        )
    
    except requests.exceptions.RequestException as e:
        return jsonify({
            'error': 'Proxy Error',
            'message': str(e)
        }), 500


if __name__ == '__main__':
    print(f"Auth Proxy Server running on port {PORT}")
    print(f"Proxying requests to: {TARGET_URL}")
    print(f"Database: {DATABASE_URL}")
    print(f"Management endpoint: http://localhost:{PORT}/credentials")
    app.run(host='0.0.0.0', port=PORT, debug=True)
