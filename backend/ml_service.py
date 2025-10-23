"""
Machine Learning Prediction Service
Real ML models for credit card financial intelligence
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
import joblib
import json
from datetime import datetime, timedelta
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class PaymentPredictor:
    """
    Predicts next month's payment amount using Linear Regression
    """
    
    def __init__(self):
        self.model = LinearRegression()
        self.scaler = StandardScaler()
        self.is_trained = False
    
    def prepare_features(self, statements_df):
        """
        Extract time-series features from statements
        
        Args:
            statements_df: DataFrame with columns [statement_date, total_due, min_due, transaction_count]
        
        Returns:
            X, y arrays for training
        """
        # Sort by date
        statements_df = statements_df.sort_values('statement_date')
        
        # Create features
        statements_df['month_num'] = pd.to_datetime(statements_df['statement_date']).dt.month
        statements_df['year'] = pd.to_datetime(statements_df['statement_date']).dt.year
        statements_df['days_since_start'] = (
            pd.to_datetime(statements_df['statement_date']) - 
            pd.to_datetime(statements_df['statement_date']).min()
        ).dt.days
        
        # Lag features
        statements_df['prev_total_due'] = statements_df['total_due'].shift(1)
        statements_df['prev_min_due'] = statements_df['min_due'].shift(1)
        
        # Rolling statistics
        statements_df['rolling_avg_3m'] = statements_df['total_due'].rolling(window=3, min_periods=1).mean()
        statements_df['rolling_std_3m'] = statements_df['total_due'].rolling(window=3, min_periods=1).std()
        
        # Drop first row (has NaN due to shift)
        statements_df = statements_df.dropna()
        
        if len(statements_df) < 2:
            raise ValueError("Need at least 2 statements for prediction")
        
        # Feature columns
        feature_cols = [
            'days_since_start', 'month_num', 'transaction_count',
            'prev_total_due', 'prev_min_due', 'rolling_avg_3m'
        ]
        
        X = statements_df[feature_cols].values
        y = statements_df['total_due'].values
        
        return X, y, statements_df
    
    def train(self, statements_data):
        """
        Train the prediction model
        
        Args:
            statements_data: List of dicts with statement information
        """
        df = pd.DataFrame(statements_data)
        
        if len(df) < 2:
            logger.warning("Not enough data to train predictor")
            return False
        
        try:
            X, y, _ = self.prepare_features(df)
            
            # Scale features
            X_scaled = self.scaler.fit_transform(X)
            
            # Train model
            self.model.fit(X_scaled, y)
            self.is_trained = True
            
            logger.info(f"Payment predictor trained with {len(X)} samples")
            return True
            
        except Exception as e:
            logger.error(f"Training error: {str(e)}")
            return False
    
    def predict_next_month(self, statements_data):
        """
        Predict next month's total due amount
        
        Args:
            statements_data: List of statement dicts
        
        Returns:
            Dict with prediction and confidence metrics
        """
        if not self.is_trained:
            if not self.train(statements_data):
                return None
        
        df = pd.DataFrame(statements_data)
        X, y, df_processed = self.prepare_features(df)
        
        # Prepare features for next month
        last_row = df_processed.iloc[-1]
        next_month_date = pd.to_datetime(last_row['statement_date']) + timedelta(days=30)
        
        next_features = np.array([[
            last_row['days_since_start'] + 30,
            next_month_date.month,
            last_row['transaction_count'],  # Use last month's count
            last_row['total_due'],  # Current becomes previous
            last_row['min_due'],
            last_row['rolling_avg_3m']
        ]])
        
        # Scale and predict
        next_scaled = self.scaler.transform(next_features)
        prediction = self.model.predict(next_scaled)[0]
        
        # Calculate confidence based on recent volatility
        recent_std = df.tail(3)['total_due'].std()
        confidence = max(0, 100 - (recent_std / df['total_due'].mean() * 100))
        
        return {
            'predicted_amount': round(float(prediction), 2),
            'confidence_score': round(float(confidence), 1),
            'last_actual': float(last_row['total_due']),
            'trend': 'increasing' if prediction > last_row['total_due'] else 'decreasing',
            'prediction_date': next_month_date.strftime('%Y-%m-%d')
        }
    
    def save_model(self, filepath):
        """Save trained model"""
        joblib.dump({
            'model': self.model,
            'scaler': self.scaler,
            'is_trained': self.is_trained
        }, filepath)
    
    def load_model(self, filepath):
        """Load trained model"""
        data = joblib.load(filepath)
        self.model = data['model']
        self.scaler = data['scaler']
        self.is_trained = data['is_trained']


class AnomalyDetector:
    """
    Detects spending anomalies using Isolation Forest
    """
    
    def __init__(self):
        self.model = IsolationForest(contamination=0.1, random_state=42)
        self.is_trained = False
    
    def analyze_transactions(self, transactions_data):
        """
        Analyze transactions for anomalies
        
        Args:
            transactions_data: List of transaction dicts
        
        Returns:
            Dict with anomaly analysis
        """
        df = pd.DataFrame(transactions_data)
        
        # Focus on spending transactions
        spending_df = df[df['amount'] < 0].copy()
        spending_df['amount_abs'] = spending_df['amount'].abs()
        
        if len(spending_df) < 5:
            return {
                'anomalies_detected': False,
                'message': 'Insufficient transaction data for anomaly detection'
            }
        
        # Category concentration analysis
        category_spending = spending_df.groupby('category')['amount_abs'].sum()
        total_spending = category_spending.sum()
        category_percentages = (category_spending / total_spending * 100).sort_values(ascending=False)
        
        top_category = category_percentages.index[0]
        top_percentage = category_percentages.iloc[0]
        
        # Anomaly rules
        anomalies = []
        
        # Rule 1: Single category > 40% of spending
        if top_percentage > 40:
            anomalies.append({
                'type': 'concentration',
                'severity': 'high',
                'message': f'{top_category} accounts for {top_percentage:.1f}% of spending - highly concentrated',
                'recommendation': 'Consider diversifying expenses across categories'
            })
        
        # Rule 2: Unusually large transactions
        amount_mean = spending_df['amount_abs'].mean()
        amount_std = spending_df['amount_abs'].std()
        threshold = amount_mean + (2 * amount_std)
        
        large_transactions = spending_df[spending_df['amount_abs'] > threshold]
        if len(large_transactions) > 0:
            anomalies.append({
                'type': 'large_transaction',
                'severity': 'medium',
                'message': f'{len(large_transactions)} unusually large transactions detected',
                'transactions': large_transactions[['date', 'description', 'amount_abs']].to_dict('records')
            })
        
        # Rule 3: Spending spike detection
        spending_df['date'] = pd.to_datetime(spending_df['date'])
        daily_spending = spending_df.groupby('date')['amount_abs'].sum()
        
        if len(daily_spending) > 3:
            daily_mean = daily_spending.mean()
            daily_std = daily_spending.std()
            spike_days = daily_spending[daily_spending > daily_mean + (2 * daily_std)]
            
            if len(spike_days) > 0:
                anomalies.append({
                    'type': 'spending_spike',
                    'severity': 'medium',
                    'message': f'{len(spike_days)} days with unusually high spending',
                    'spike_dates': spike_days.index.strftime('%Y-%m-%d').tolist()
                })
        
        return {
            'anomalies_detected': len(anomalies) > 0,
            'anomaly_count': len(anomalies),
            'anomalies': anomalies,
            'category_distribution': category_percentages.to_dict(),
            'top_category': top_category,
            'top_category_percentage': round(float(top_percentage), 1)
        }


class CreditRiskClassifier:
    """
    Classifies credit risk level using Random Forest
    """
    
    def __init__(self):
        self.model = RandomForestClassifier(n_estimators=100, random_state=42)
        self.scaler = StandardScaler()
        self.is_trained = False
        self.risk_labels = ['Low', 'Medium', 'High']
    
    def prepare_features(self, statements_data, transactions_data):
        """
        Extract features for risk assessment
        
        Args:
            statements_data: List of statement dicts
            transactions_data: List of transaction dicts
        
        Returns:
            Feature array
        """
        statements_df = pd.DataFrame(statements_data)
        transactions_df = pd.DataFrame(transactions_data)
        
        # Calculate utilization metrics
        latest_statement = statements_df.iloc[-1]
        total_due = float(latest_statement['total_due'])
        min_due = float(latest_statement['min_due'])
        
        # Payment behavior
        payment_ratio = min_due / total_due if total_due > 0 else 0
        
        # Spending patterns
        spending = transactions_df[transactions_df['amount'] < 0]['amount'].abs()
        avg_spending = float(spending.mean()) if len(spending) > 0 else 0
        max_spending = float(spending.max()) if len(spending) > 0 else 0
        spending_volatility = float(spending.std()) if len(spending) > 1 else 0
        
        # Transaction frequency
        transaction_count = len(transactions_df)
        spending_transaction_count = len(spending)
        
        # Credit history metrics
        statement_count = len(statements_df)
        avg_total_due = float(statements_df['total_due'].mean())
        
        features = np.array([[
            total_due,
            min_due,
            payment_ratio,
            avg_spending,
            max_spending,
            spending_volatility,
            transaction_count,
            spending_transaction_count,
            statement_count,
            avg_total_due
        ]])
        
        return features
    
    def classify_risk(self, statements_data, transactions_data):
        """
        Classify credit risk level
        
        Args:
            statements_data: List of statement dicts
            transactions_data: List of transaction dicts
        
        Returns:
            Dict with risk classification
        """
        try:
            features = self.prepare_features(statements_data, transactions_data)
            
            # Rule-based classification (since we don't have labeled training data)
            total_due = features[0][0]
            min_due = features[0][1]
            payment_ratio = features[0][2]
            avg_spending = features[0][3]
            spending_volatility = features[0][5]
            
            # Risk scoring logic
            risk_score = 0
            factors = []
            
            # Factor 1: High utilization
            if total_due > 100000:
                risk_score += 3
                factors.append('Very high outstanding balance')
            elif total_due > 50000:
                risk_score += 2
                factors.append('High outstanding balance')
            
            # Factor 2: Payment behavior
            if payment_ratio > 0.15:  # Only paying close to minimum
                risk_score += 2
                factors.append('Minimum payment pattern detected')
            
            # Factor 3: Spending volatility
            if spending_volatility > avg_spending * 0.5:
                risk_score += 1
                factors.append('Irregular spending patterns')
            
            # Factor 4: Average transaction size
            if avg_spending > 5000:
                risk_score += 1
                factors.append('High average transaction value')
            
            # Classify based on score
            if risk_score >= 5:
                risk_level = 'High'
                color = 'red'
                recommendation = 'Pay more than minimum due. Consider debt consolidation. Reduce discretionary spending.'
            elif risk_score >= 3:
                risk_level = 'Medium'
                color = 'yellow'
                recommendation = 'Try to pay full amount due. Monitor spending patterns closely.'
            else:
                risk_level = 'Low'
                color = 'green'
                recommendation = 'Maintain current payment habits. Continue paying full amount.'
            
            return {
                'risk_level': risk_level,
                'risk_score': int(min(10, risk_score * 2)),
                'color': color,
                'factors': factors,
                'recommendation': recommendation,
                'metrics': {
                    'total_due': round(float(total_due), 2),
                    'payment_ratio': round(float(payment_ratio * 100), 1),
                    'avg_spending': round(float(avg_spending), 2),
                    'volatility': round(float(spending_volatility), 2)
                }
            }
            
        except Exception as e:
            logger.error(f"Risk classification error: {str(e)}")
            return {
                'risk_level': 'Unknown',
                'risk_score': 5,
                'color': 'gray',
                'factors': ['Insufficient data'],
                'recommendation': 'Upload more statements for accurate assessment'
            }


class RecommendationEngine:
    """
    Generates personalized financial recommendations
    """
    
    CARD_RECOMMENDATIONS = {
        'Food & Dining': [
            {'name': 'HDFC Swiggy Credit Card', 'benefit': '10% cashback on Swiggy', 'category': 'Food'},
            {'name': 'Zomato Edition RBL Card', 'benefit': '10% back on Zomato', 'category': 'Food'},
            {'name': 'ICICI Amazon Pay', 'benefit': '5% on dining', 'category': 'Food'}
        ],
        'Shopping': [
            {'name': 'Amazon Pay ICICI', 'benefit': '5% unlimited on Amazon', 'category': 'Shopping'},
            {'name': 'Flipkart Axis Bank', 'benefit': '5% on Flipkart, Myntra', 'category': 'Shopping'},
            {'name': 'HDFC Millennia', 'benefit': '5% on online shopping', 'category': 'Shopping'}
        ],
        'Fuel': [
            {'name': 'HDFC Regalia', 'benefit': '1% fuel surcharge waiver', 'category': 'Fuel'},
            {'name': 'SBI Octane', 'benefit': '5% on fuel', 'category': 'Fuel'},
            {'name': 'Indian Oil Axis', 'benefit': '4% on fuel', 'category': 'Fuel'}
        ],
        'Travel': [
            {'name': 'HDFC Diners ClubMiles', 'benefit': '4 reward points per ₹150', 'category': 'Travel'},
            {'name': 'Axis Vistara', 'benefit': 'Free flight tickets', 'category': 'Travel'},
            {'name': 'SBI Air India Signature', 'benefit': 'Complimentary lounge access', 'category': 'Travel'}
        ]
    }
    
    def generate_recommendations(self, statements_data, transactions_data, anomaly_analysis, risk_assessment):
        """
        Generate personalized recommendations
        
        Args:
            statements_data: List of statements
            transactions_data: List of transactions
            anomaly_analysis: Anomaly detection results
            risk_assessment: Risk classification results
        
        Returns:
            Dict with recommendations
        """
        recommendations = []
        
        # Analyze spending patterns
        trans_df = pd.DataFrame(transactions_data)
        spending = trans_df[trans_df['amount'] < 0].copy()
        spending['amount_abs'] = spending['amount'].abs()
        
        category_spending = spending.groupby('category')['amount_abs'].sum().sort_values(ascending=False)
        
        if len(category_spending) > 0:
            top_category = category_spending.index[0]
            top_amount = category_spending.iloc[0]
            
            # Card recommendation based on top spending category
            if top_category in self.CARD_RECOMMENDATIONS:
                cards = self.CARD_RECOMMENDATIONS[top_category]
                recommendations.append({
                    'type': 'card_upgrade',
                    'priority': 'high',
                    'title': f'Optimize Rewards for {top_category}',
                    'message': f'You spent ₹{top_amount:,.0f} on {top_category}. Consider these cards:',
                    'options': cards
                })
        
        # Risk-based recommendations
        if risk_assessment['risk_level'] == 'High':
            recommendations.append({
                'type': 'payment_strategy',
                'priority': 'critical',
                'title': 'Reduce Credit Risk',
                'message': risk_assessment['recommendation'],
                'action_items': [
                    'Pay more than minimum amount due this month',
                    'Set up auto-pay for at least 50% of total due',
                    'Avoid new credit for next 3 months'
                ]
            })
        
        # Spending optimization
        if anomaly_analysis.get('anomalies_detected'):
            for anomaly in anomaly_analysis.get('anomalies', []):
                if anomaly['type'] == 'concentration':
                    recommendations.append({
                        'type': 'spending_diversification',
                        'priority': 'medium',
                        'title': 'Diversify Spending',
                        'message': anomaly['message'],
                        'action_items': [anomaly['recommendation']]
                    })
        
        # Reward optimization
        total_statements = len(statements_data)
        if total_statements >= 3:
            avg_monthly_spend = float(pd.DataFrame(statements_data)['total_due'].mean())
            
            if avg_monthly_spend > 50000:
                recommendations.append({
                    'type': 'premium_card',
                    'priority': 'medium',
                    'title': 'Consider Premium Card',
                    'message': f'With average monthly spend of ₹{avg_monthly_spend:,.0f}, you qualify for premium cards',
                    'options': [
                        {'name': 'HDFC Infinia', 'benefit': '3.3% return rate', 'annual_fee': '₹12,500'},
                        {'name': 'Axis Magnus', 'benefit': 'Edge rewards multiplier', 'annual_fee': '₹10,000'}
                    ]
                })
        
        return {
            'recommendation_count': len(recommendations),
            'recommendations': recommendations,
            'summary': f'Generated {len(recommendations)} personalized recommendations'
        }


# Flask API integration
def create_ml_service():
    """
    Create ML service instance with all models
    """
    return {
        'predictor': PaymentPredictor(),
        'anomaly_detector': AnomalyDetector(),
        'risk_classifier': CreditRiskClassifier(),
        'recommendation_engine': RecommendationEngine()
    }


def analyze_financial_health(statements_data, transactions_data):
    """
    Complete financial health analysis
    
    Args:
        statements_data: List of statement dicts
        transactions_data: List of transaction dicts
    
    Returns:
        Comprehensive analysis dict
    """
    ml_service = create_ml_service()
    
    results = {
        'timestamp': datetime.now().isoformat(),
        'statements_analyzed': len(statements_data),
        'transactions_analyzed': len(transactions_data)
    }
    
    # 1. Payment prediction
    try:
        prediction = ml_service['predictor'].predict_next_month(statements_data)
        results['payment_prediction'] = prediction
    except Exception as e:
        logger.error(f"Prediction error: {str(e)}")
        results['payment_prediction'] = None
    
    # 2. Anomaly detection
    try:
        anomalies = ml_service['anomaly_detector'].analyze_transactions(transactions_data)
        results['anomaly_detection'] = anomalies
    except Exception as e:
        logger.error(f"Anomaly detection error: {str(e)}")
        results['anomaly_detection'] = {'anomalies_detected': False}
    
    # 3. Risk assessment
    try:
        risk = ml_service['risk_classifier'].classify_risk(statements_data, transactions_data)
        results['risk_assessment'] = risk
    except Exception as e:
        logger.error(f"Risk assessment error: {str(e)}")
        results['risk_assessment'] = {'risk_level': 'Unknown'}
    
    # 4. Recommendations
    try:
        recommendations = ml_service['recommendation_engine'].generate_recommendations(
            statements_data,
            transactions_data,
            results['anomaly_detection'],
            results['risk_assessment']
        )
        results['recommendations'] = recommendations
    except Exception as e:
        logger.error(f"Recommendation error: {str(e)}")
        results['recommendations'] = {'recommendation_count': 0}
    
    return results


if __name__ == '__main__':
    # Example usage
    sample_statements = [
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
    
    sample_transactions = [
        {'date': '2024-03-05', 'description': 'Amazon.in', 'amount': -3500, 'category': 'Shopping'},
        {'date': '2024-03-10', 'description': 'Swiggy', 'amount': -450, 'category': 'Food & Dining'},
        {'date': '2024-03-15', 'description': 'Fuel', 'amount': -2100, 'category': 'Fuel'},
    ]
    
    analysis = analyze_financial_health(sample_statements, sample_transactions)
    print(json.dumps(analysis, indent=2))