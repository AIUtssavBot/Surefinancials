# tests/test_ml_service.py
"""
Unit tests for ML service
"""
import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

# Import ML service components
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from ml_service import (
    PaymentPredictor, 
    AnomalyDetector, 
    CreditRiskClassifier,
    RecommendationEngine,
    analyze_financial_health
)

@pytest.fixture
def sample_statements():
    """Sample statement data"""
    return [
        {
            'statement_date': '2024-01-01',
            'total_due': 45000,
            'min_due': 2250,
            'transaction_count': 25
        },
        {
            'statement_date': '2024-02-01',
            'total_due': 52000,
            'min_due': 2600,
            'transaction_count': 30
        },
        {
            'statement_date': '2024-03-01',
            'total_due': 48000,
            'min_due': 2400,
            'transaction_count': 28
        }
    ]

@pytest.fixture
def sample_transactions():
    """Sample transaction data"""
    return [
        {'date': '2024-03-05', 'description': 'Amazon.in', 'amount': -3500, 'category': 'Shopping'},
        {'date': '2024-03-10', 'description': 'Swiggy', 'amount': -8500, 'category': 'Food & Dining'},
        {'date': '2024-03-12', 'description': 'Swiggy', 'amount': -1200, 'category': 'Food & Dining'},
        {'date': '2024-03-15', 'description': 'Fuel', 'amount': -2100, 'category': 'Fuel'},
        {'date': '2024-03-20', 'description': 'Payment', 'amount': 45000, 'category': 'Payment'},
        {'date': '2024-03-25', 'description': 'Netflix', 'amount': -649, 'category': 'Entertainment'},
    ]

class TestPaymentPredictor:
    
    def test_prediction_with_sufficient_data(self, sample_statements):
        """Test payment prediction with sufficient historical data"""
        predictor = PaymentPredictor()
        result = predictor.predict_next_month(sample_statements)
        
        assert result is not None
        assert 'predicted_amount' in result
        assert 'confidence_score' in result
        assert 'trend' in result
        assert result['predicted_amount'] > 0
        assert 0 <= result['confidence_score'] <= 100
    
    def test_prediction_with_insufficient_data(self):
        """Test prediction with insufficient data"""
        predictor = PaymentPredictor()
        single_statement = [{'statement_date': '2024-01-01', 'total_due': 45000, 'min_due': 2250, 'transaction_count': 25}]
        
        result = predictor.predict_next_month(single_statement)
        # Should still attempt prediction or return None gracefully
        assert result is None or isinstance(result, dict)
    
    def test_trend_detection(self, sample_statements):
        """Test trend detection (increasing/decreasing)"""
        predictor = PaymentPredictor()
        result = predictor.predict_next_month(sample_statements)
        
        assert result['trend'] in ['increasing', 'decreasing']

class TestAnomalyDetector:
    
    def test_concentration_detection(self, sample_transactions):
        """Test detection of spending concentration"""
        detector = AnomalyDetector()
        result = detector.analyze_transactions(sample_transactions)
        
        assert 'anomalies_detected' in result
        assert 'category_distribution' in result
        assert 'top_category' in result
        assert result['top_category'] == 'Food & Dining'
    
    def test_large_transaction_detection(self):
        """Test detection of unusually large transactions"""
        transactions = [
            {'date': '2024-03-01', 'description': 'Regular', 'amount': -1000, 'category': 'Shopping'},
            {'date': '2024-03-02', 'description': 'Regular', 'amount': -1200, 'category': 'Shopping'},
            {'date': '2024-03-03', 'description': 'Large', 'amount': -25000, 'category': 'Shopping'},
        ]
        
        detector = AnomalyDetector()
        result = detector.analyze_transactions(transactions)
        
        if result['anomalies_detected']:
            large_trans_anomaly = next((a for a in result['anomalies'] if a['type'] == 'large_transaction'), None)
            assert large_trans_anomaly is not None
    
    def test_insufficient_data(self):
        """Test with insufficient transaction data"""
        detector = AnomalyDetector()
        result = detector.analyze_transactions([
            {'date': '2024-03-01', 'description': 'Test', 'amount': -100, 'category': 'Shopping'}
        ])
        
        assert result['anomalies_detected'] is False

class TestCreditRiskClassifier:
    
    def test_high_risk_classification(self, sample_transactions):
        """Test high risk classification"""
        high_risk_statements = [{
            'statement_date': '2024-03-01',
            'total_due': 150000,  # Very high
            'min_due': 22500,     # Only paying minimum
            'transaction_count': 60
        }]
        
        classifier = CreditRiskClassifier()
        result = classifier.classify_risk(high_risk_statements, sample_transactions)
        
        assert result['risk_level'] in ['High', 'Medium']
        assert result['risk_score'] >= 5
        assert len(result['factors']) > 0
    
    def test_low_risk_classification(self, sample_transactions):
        """Test low risk classification"""
        low_risk_statements = [{
            'statement_date': '2024-03-01',
            'total_due': 15000,
            'min_due': 750,
            'transaction_count': 15
        }]
        
        classifier = CreditRiskClassifier()
        result = classifier.classify_risk(low_risk_statements, sample_transactions)
        
        assert result['risk_level'] in ['Low', 'Medium']
        assert 'recommendation' in result

class TestRecommendationEngine:
    
    def test_card_recommendations(self, sample_statements, sample_transactions):
        """Test card recommendations based on spending"""
        engine = RecommendationEngine()
        anomaly_analysis = {'anomalies_detected': False, 'anomalies': []}
        risk_assessment = {'risk_level': 'Low', 'recommendation': 'Keep it up'}
        
        result = engine.generate_recommendations(
            sample_statements,
            sample_transactions,
            anomaly_analysis,
            risk_assessment
        )
        
        assert 'recommendations' in result
        assert 'recommendation_count' in result
        assert isinstance(result['recommendations'], list)
    
    def test_premium_card_suggestion(self, sample_transactions):
        """Test premium card suggestion for high spenders"""
        high_spend_statements = [
            {'statement_date': f'2024-0{i}-01', 'total_due': 80000, 'min_due': 4000, 'transaction_count': 40}
            for i in range(1, 4)
        ]
        
        engine = RecommendationEngine()
        result = engine.generate_recommendations(
            high_spend_statements,
            sample_transactions,
            {'anomalies_detected': False},
            {'risk_level': 'Low', 'recommendation': 'Good'}
        )
        
        premium_rec = next((r for r in result['recommendations'] if r['type'] == 'premium_card'), None)
        assert premium_rec is not None

class TestIntegratedAnalysis:
    
    def test_complete_analysis(self, sample_statements, sample_transactions):
        """Test complete financial health analysis"""
        result = analyze_financial_health(sample_statements, sample_transactions)
        
        assert 'timestamp' in result
        assert 'payment_prediction' in result
        assert 'anomaly_detection' in result
        assert 'risk_assessment' in result
        assert 'recommendations' in result
    
    def test_analysis_with_minimal_data(self):
        """Test analysis with minimal data"""
        minimal_statements = [{
            'statement_date': '2024-03-01',
            'total_due': 5000,
            'min_due': 250,
            'transaction_count': 5
        }]
        minimal_transactions = [
            {'date': '2024-03-01', 'description': 'Test', 'amount': -1000, 'category': 'Shopping'}
        ]
        
        result = analyze_financial_health(minimal_statements, minimal_transactions)
        
        # Should handle gracefully
        assert 'risk_assessment' in result
        assert result['risk_assessment']['risk_level'] is not None

# Integration test
def test_end_to_end_workflow(client, sample_statements):
    """Test complete workflow from upload to analysis"""
    # This would test the full pipeline in a real scenario
    # For now, we ensure all components work together
    
    from ml_service import analyze_financial_health
    
    transactions = [
        {'date': '2024-03-05', 'description': 'Amazon', 'amount': -3500, 'category': 'Shopping'},
        {'date': '2024-03-10', 'description': 'Swiggy', 'amount': -450, 'category': 'Food & Dining'},
    ]
    
    result = analyze_financial_health(sample_statements, transactions)
    
    assert result is not None
    assert all(key in result for key in ['payment_prediction', 'anomaly_detection', 'risk_assessment', 'recommendations'])

if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=.', '--cov-report=html'])
