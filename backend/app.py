"""
Credit Card Statement Parser API
Backend service for parsing Indian bank credit card statements
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
import pdfplumber
import re
from datetime import datetime
import os
from decimal import Decimal
import logging

app = Flask(__name__)
CORS(app)

# Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///statements.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = '/tmp/uploads'

db = SQLAlchemy(app)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database Models
class Statement(db.Model):
    __tablename__ = 'statements'
    
    id = db.Column(db.String(100), primary_key=True)
    user_id = db.Column(db.String(100), nullable=False, index=True)
    issuer = db.Column(db.String(100), nullable=False)
    card_number = db.Column(db.String(20), nullable=False)
    statement_date = db.Column(db.Date, nullable=False)
    due_date = db.Column(db.Date)
    total_due = db.Column(db.Numeric(10, 2), nullable=False)
    min_due = db.Column(db.Numeric(10, 2), nullable=False)
    reward_points = db.Column(db.Integer, default=0)
    risk_score = db.Column(db.Integer, default=5)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    transactions = db.relationship('Transaction', backref='statement', cascade='all, delete-orphan')

class Transaction(db.Model):
    __tablename__ = 'transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    statement_id = db.Column(db.String(100), db.ForeignKey('statements.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    description = db.Column(db.String(500), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    category = db.Column(db.String(50), default='Miscellaneous')
    
    def to_dict(self):
        return {
            'date': self.date.isoformat(),
            'description': self.description,
            'amount': float(self.amount),
            'category': self.category
        }

# PDF Parser Class
class StatementParser:
    """
    Multi-bank PDF parser for Indian credit card statements
    Supports: HDFC, ICICI, Axis Bank, SBI Card, Kotak Mahindra
    """
    
    BANK_PATTERNS = {
        'HDFC': {
            'name': r'HDFC Bank',
            'card': r'Card\s*Number[:\s]+[X*]+(\d{4})',
            'statement_date': r'Statement\s*Date[:\s]+(\d{2}[/-]\d{2}[/-]\d{4})',
            'total_due': r'Total\s*Amount\s*Due[:\s]+Rs\.?\s*([\d,]+\.?\d*)',
            'min_due': r'Minimum\s*(?:Amount\s*)?Due[:\s]+Rs\.?\s*([\d,]+\.?\d*)',
            'rewards': r'Reward\s*Points[:\s]+([\d,]+)',
            'transaction': r'(\d{2}/\d{2}/\d{2,4})\s+(.+?)\s+([\d,]+\.?\d*)\s*(?:Dr|Cr)?'
        },
        'ICICI': {
            'name': r'ICICI Bank',
            'card': r'Card\s*(?:No|Number)[:\s]+[X*]+(\d{4})',
            'statement_date': r'Statement\s*Date[:\s]+(\d{2}[/-]\d{2}[/-]\d{4})',
            'total_due': r'Total\s*(?:Amount\s*)?Due[:\s]+(?:INR|Rs\.?)\s*([\d,]+\.?\d*)',
            'min_due': r'Minimum\s*(?:Payment\s*)?Due[:\s]+(?:INR|Rs\.?)\s*([\d,]+\.?\d*)',
            'rewards': r'Reward\s*Points[:\s]+([\d,]+)',
            'transaction': r'(\d{2}/\d{2}/\d{2,4})\s+(.+?)\s+([\d,]+\.?\d*)'
        },
        'AXIS': {
            'name': r'Axis Bank',
            'card': r'Card\s*Number[:\s]+[X*]+(\d{4})',
            'statement_date': r'Statement\s*Date[:\s]+(\d{2}[/-]\d{2}[/-]\d{4})',
            'total_due': r'Total\s*Amount\s*Due[:\s]+Rs\.?\s*([\d,]+\.?\d*)',
            'min_due': r'Minimum\s*Amount\s*Due[:\s]+Rs\.?\s*([\d,]+\.?\d*)',
            'rewards': r'(?:EDGE\s*)?Reward\s*Points[:\s]+([\d,]+)',
            'transaction': r'(\d{2}/\d{2}/\d{2,4})\s+(.+?)\s+([\d,]+\.?\d*)'
        },
        'SBI': {
            'name': r'SBI Card',
            'card': r'Card\s*Number[:\s]+[X*]+(\d{4})',
            'statement_date': r'Statement\s*Date[:\s]+(\d{2}[/-]\d{2}[/-]\d{4})',
            'total_due': r'Total\s*Amount\s*Due[:\s]+Rs\.?\s*([\d,]+\.?\d*)',
            'min_due': r'Minimum\s*(?:Payment\s*)?Due[:\s]+Rs\.?\s*([\d,]+\.?\d*)',
            'rewards': r'Reward\s*Points[:\s]+([\d,]+)',
            'transaction': r'(\d{2}/\d{2}/\d{2,4})\s+(.+?)\s+([\d,]+\.?\d*)'
        }
    }
    
    CATEGORY_KEYWORDS = {
        'Food & Dining': ['swiggy', 'zomato', 'restaurant', 'cafe', 'food', 'dominos', 'mcdonald', 'kfc'],
        'Shopping': ['amazon', 'flipkart', 'myntra', 'shopping', 'mall', 'store', 'retail'],
        'Fuel': ['petrol', 'diesel', 'fuel', 'hp', 'bharat petroleum', 'indian oil', 'shell'],
        'Utilities': ['electricity', 'water', 'gas', 'utility', 'bill payment'],
        'Entertainment': ['netflix', 'amazon prime', 'hotstar', 'spotify', 'movie', 'cinema'],
        'Travel': ['uber', 'ola', 'flight', 'hotel', 'irctc', 'makemytrip', 'goibibo'],
        'Healthcare': ['pharmacy', 'hospital', 'clinic', 'medical', 'apollo', 'medicine'],
        'Insurance': ['insurance', 'policy premium'],
        'EMI': ['emi', 'installment', 'equated monthly']
    }
    
    @staticmethod
    def parse_indian_number(text):
        """Convert Indian number format to float"""
        if not text:
            return 0.0
        # Remove commas and convert
        cleaned = re.sub(r'[,\s]', '', str(text))
        try:
            return float(cleaned)
        except ValueError:
            return 0.0
    
    @staticmethod
    def parse_date(date_str):
        """Parse various date formats"""
        formats = ['%d/%m/%Y', '%d-%m-%Y', '%d/%m/%y', '%d-%m-%y']
        for fmt in formats:
            try:
                return datetime.strptime(date_str.strip(), fmt).date()
            except ValueError:
                continue
        return None
    
    @staticmethod
    def categorize_transaction(description):
        """Categorize transaction based on description"""
        desc_lower = description.lower()
        
        # Check payment/credit first
        if any(word in desc_lower for word in ['payment', 'credit', 'reversal', 'refund']):
            return 'Payment'
        
        # Check other categories
        for category, keywords in StatementParser.CATEGORY_KEYWORDS.items():
            if any(keyword in desc_lower for keyword in keywords):
                return category
        
        return 'Miscellaneous'
    
    @staticmethod
    def detect_bank(text):
        """Detect which bank issued the statement"""
        text_lower = text.lower()
        if 'hdfc' in text_lower:
            return 'HDFC'
        elif 'icici' in text_lower:
            return 'ICICI'
        elif 'axis' in text_lower:
            return 'AXIS'
        elif 'sbi' in text_lower:
            return 'SBI'
        return None
    
    @staticmethod
    def calculate_risk_score(total_due, min_due, transaction_count):
        """Calculate risk score based on utilization and payment patterns"""
        if total_due <= 0:
            return 1
        
        # Base score on MAD ratio
        mad_ratio = (min_due / total_due) * 100 if total_due > 0 else 5
        
        # High spending -> higher risk
        if total_due > 100000:
            score = 8
        elif total_due > 50000:
            score = 6
        elif total_due > 20000:
            score = 4
        else:
            score = 2
        
        # Adjust for transaction patterns
        if transaction_count > 50:
            score += 1
        
        return min(10, max(1, score))
    
    def parse(self, pdf_path):
        """Main parsing function"""
        try:
            with pdfplumber.open(pdf_path) as pdf:
                # Extract all text
                full_text = ''
                for page in pdf.pages:
                    full_text += page.extract_text() + '\n'
                
                # Detect bank
                bank = self.detect_bank(full_text)
                if not bank:
                    return {'success': False, 'error': 'Unable to detect bank issuer'}
                
                patterns = self.BANK_PATTERNS[bank]
                
                # Extract summary information
                issuer_match = re.search(patterns['name'], full_text, re.IGNORECASE)
                card_match = re.search(patterns['card'], full_text)
                date_match = re.search(patterns['statement_date'], full_text)
                total_match = re.search(patterns['total_due'], full_text)
                min_match = re.search(patterns['min_due'], full_text)
                rewards_match = re.search(patterns['rewards'], full_text)
                
                if not all([card_match, date_match, total_match, min_match]):
                    return {'success': False, 'error': 'Missing required fields in statement'}
                
                # Parse summary data
                card_number = card_match.group(1)
                statement_date = self.parse_date(date_match.group(1))
                total_due = self.parse_indian_number(total_match.group(1))
                min_due = self.parse_indian_number(min_match.group(1))
                reward_points = int(self.parse_indian_number(rewards_match.group(1))) if rewards_match else 0
                
                # Extract transactions
                transactions = []
                transaction_matches = re.finditer(patterns['transaction'], full_text)
                
                for match in transaction_matches:
                    trans_date = self.parse_date(match.group(1))
                    description = match.group(2).strip()
                    amount = self.parse_indian_number(match.group(3))
                    
                    if trans_date and description and amount != 0:
                        # Determine if debit or credit
                        is_credit = any(word in description.lower() for word in ['payment', 'credit', 'reversal', 'refund'])
                        amount = amount if is_credit else -amount
                        
                        category = self.categorize_transaction(description)
                        
                        transactions.append({
                            'date': trans_date.isoformat(),
                            'description': description[:500],  # Limit length
                            'amount': amount,
                            'category': category
                        })
                
                # Calculate risk score
                risk_score = self.calculate_risk_score(total_due, min_due, len(transactions))
                
                return {
                    'success': True,
                    'data': {
                        'issuer': issuer_match.group(0) if issuer_match else f'{bank} Bank',
                        'card_number': card_number,
                        'statement_date': statement_date.isoformat(),
                        'due_date': None,  # Can be extracted if needed
                        'total_due': total_due,
                        'min_due': min_due,
                        'reward_points': reward_points,
                        'risk_score': risk_score,
                        'transactions': transactions
                    }
                }
                
        except Exception as e:
            logger.error(f"Parsing error: {str(e)}")
            return {'success': False, 'error': f'Parsing failed: {str(e)}'}

# API Routes
@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({'status': 'healthy', 'version': '1.0.0'})

@app.route('/api/parse', methods=['POST'])
def parse_statement():
    """Parse uploaded PDF statement"""
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'No file uploaded'}), 400
    
    file = request.files['file']
    user_id = request.form.get('user_id', 'anonymous')
    
    if file.filename == '':
        return jsonify({'success': False, 'error': 'Empty filename'}), 400
    
    if not file.filename.lower().endswith('.pdf'):
        return jsonify({'success': False, 'error': 'Only PDF files allowed'}), 400
    
    try:
        # Save file temporarily
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        file.save(filepath)
        
        # Parse the PDF
        parser = StatementParser()
        result = parser.parse(filepath)
        
        # Clean up temp file
        os.remove(filepath)
        
        if not result['success']:
            return jsonify(result), 400
        
        # Save to database
        data = result['data']
        statement_id = f"{data['card_number']}_{data['statement_date'].replace('-', '')}"
        
        # Check if statement already exists
        existing = Statement.query.filter_by(id=statement_id, user_id=user_id).first()
        if existing:
            return jsonify({
                'success': False, 
                'error': 'Statement already exists for this card and date'
            }), 409
        
        # Create statement record
        statement = Statement(
            id=statement_id,
            user_id=user_id,
            issuer=data['issuer'],
            card_number=data['card_number'],
            statement_date=datetime.fromisoformat(data['statement_date']).date(),
            total_due=data['total_due'],
            min_due=data['min_due'],
            reward_points=data['reward_points'],
            risk_score=data['risk_score']
        )
        
        # Create transaction records
        for trans in data['transactions']:
            transaction = Transaction(
                statement_id=statement_id,
                date=datetime.fromisoformat(trans['date']).date(),
                description=trans['description'],
                amount=trans['amount'],
                category=trans['category']
            )
            statement.transactions.append(transaction)
        
        db.session.add(statement)
        db.session.commit()
        
        logger.info(f"Successfully parsed and saved statement {statement_id} for user {user_id}")
        
        return jsonify({
            'success': True,
            'data': {
                'id': statement_id,
                'issuer': data['issuer'],
                'card_number': data['card_number'],
                'statement_date': data['statement_date'],
                'total_due': float(data['total_due']),
                'min_due': float(data['min_due']),
                'reward_points': data['reward_points'],
                'risk_score': data['risk_score'],
                'transaction_count': len(data['transactions'])
            }
        })
        
    except Exception as e:
        logger.error(f"Error processing upload: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/statements/<user_id>', methods=['GET'])
def get_statements(user_id):
    """Get all statements for a user"""
    try:
        statements = Statement.query.filter_by(user_id=user_id).order_by(Statement.statement_date.desc()).all()
        
        return jsonify({
            'success': True,
            'data': [{
                'id': s.id,
                'issuer': s.issuer,
                'card_number': s.card_number,
                'statement_date': s.statement_date.isoformat(),
                'total_due': float(s.total_due),
                'min_due': float(s.min_due),
                'reward_points': s.reward_points,
                'risk_score': s.risk_score,
                'transaction_count': len(s.transactions)
            } for s in statements]
        })
    except Exception as e:
        logger.error(f"Error fetching statements: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/statement/<statement_id>/transactions', methods=['GET'])
def get_transactions(statement_id):
    """Get all transactions for a statement"""
    try:
        statement = Statement.query.get(statement_id)
        if not statement:
            return jsonify({'success': False, 'error': 'Statement not found'}), 404
        
        return jsonify({
            'success': True,
            'data': [t.to_dict() for t in statement.transactions]
        })
    except Exception as e:
        logger.error(f"Error fetching transactions: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/statement/<statement_id>', methods=['DELETE'])
def delete_statement(statement_id):
    """Delete a statement"""
    try:
        statement = Statement.query.get(statement_id)
        if not statement:
            return jsonify({'success': False, 'error': 'Statement not found'}), 404
        
        db.session.delete(statement)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Statement deleted'})
    except Exception as e:
        logger.error(f"Error deleting statement: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

# Initialize database
with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)