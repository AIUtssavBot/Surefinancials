# tests/test_parser.py
"""
Unit tests for PDF parser
"""
import pytest
import sys
import os
from datetime import date

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import StatementParser, app, db

@pytest.fixture
def parser():
    return StatementParser()

@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    
    with app.test_client() as client:
        with app.app_context():
            db.create_all()
        yield client
        with app.app_context():
            db.drop_all()

class TestStatementParser:
    
    def test_parse_indian_number(self, parser):
        """Test Indian number format parsing"""
        assert parser.parse_indian_number('1,23,456.78') == 123456.78
        assert parser.parse_indian_number('45,000') == 45000.0
        assert parser.parse_indian_number('1,50,000.50') == 150000.50
        assert parser.parse_indian_number('invalid') == 0.0
    
    def test_parse_date(self, parser):
        """Test date parsing"""
        assert parser.parse_date('01/12/2024') == date(2024, 12, 1)
        assert parser.parse_date('15-03-2024') == date(2024, 3, 15)
        assert parser.parse_date('01/12/24') == date(2024, 12, 1)
        assert parser.parse_date('invalid') is None
    
    def test_categorize_transaction(self, parser):
        """Test transaction categorization"""
        assert parser.categorize_transaction('Amazon.in Shopping') == 'Shopping'
        assert parser.categorize_transaction('Swiggy Food Order') == 'Food & Dining'
        assert parser.categorize_transaction('HP Petrol Pump') == 'Fuel'
        assert parser.categorize_transaction('Netflix Subscription') == 'Entertainment'
        assert parser.categorize_transaction('Payment Received') == 'Payment'
        assert parser.categorize_transaction('Unknown Merchant') == 'Miscellaneous'
    
    def test_detect_bank(self, parser):
        """Test bank detection"""
        assert parser.detect_bank('HDFC Bank Credit Card Statement') == 'HDFC'
        assert parser.detect_bank('ICICI Bank Statement') == 'ICICI'
        assert parser.detect_bank('Axis Bank Card') == 'AXIS'
        assert parser.detect_bank('SBI Card Statement') == 'SBI'
        assert parser.detect_bank('Unknown Bank') is None
    
    def test_calculate_risk_score(self, parser):
        """Test risk score calculation"""
        # High risk scenario
        score = parser.calculate_risk_score(120000, 6000, 60)
        assert score >= 7
        
        # Medium risk scenario
        score = parser.calculate_risk_score(45000, 2250, 30)
        assert 4 <= score <= 7
        
        # Low risk scenario
        score = parser.calculate_risk_score(15000, 750, 20)
        assert score <= 5

class TestAPIEndpoints:
    
    def test_health_check(self, client):
        """Test health check endpoint"""
        response = client.get('/health')
        assert response.status_code == 200
        data = response.get_json()
        assert data['status'] == 'healthy'
        assert 'version' in data
    
    def test_parse_missing_file(self, client):
        """Test parse endpoint with missing file"""
        response = client.post('/api/parse')
        assert response.status_code == 400
        data = response.get_json()
        assert data['success'] is False
        assert 'No file uploaded' in data['error']
    
    def test_parse_invalid_file_type(self, client):
        """Test parse endpoint with invalid file type"""
        from io import BytesIO
        
        data = {
            'file': (BytesIO(b'not a pdf'), 'test.txt'),
            'user_id': 'test_user'
        }
        response = client.post('/api/parse', data=data, content_type='multipart/form-data')
        assert response.status_code == 400
        data = response.get_json()
        assert 'Only PDF files allowed' in data['error']
    
    def test_get_statements_empty(self, client):
        """Test getting statements for user with no data"""
        response = client.get('/api/statements/new_user')
        assert response.status_code == 200
        data = response.get_json()
        assert data['success'] is True
        assert len(data['data']) == 0
    
    def test_delete_nonexistent_statement(self, client):
        """Test deleting non-existent statement"""
        response = client.delete('/api/statement/fake_id')
        assert response.status_code == 404
        data = response.get_json()
        assert data['success'] is False