import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.preprocessing import StandardScaler
import datetime

class ShiftDemandPredictor:
    def __init__(self):
        self.model = GradientBoostingRegressor(n_estimators=100, learning_rate=0.1, max_depth=6, random_state=42)
        self.scaler = StandardScaler()
        self.feature_names = ['day_of_week', 'shift_type', 'is_holiday', 'is_weekend', 'month', 'season_factor', 'historical_trend']
        self._train_advanced_model()
        
        # New models for risk and behavior
        self.risk_model = GradientBoostingRegressor(n_estimators=50, max_depth=4, random_state=7)
        self.compatibility_matrix = {} # Employee pair -> compatibility score
        self._initialize_behavioral_models()

    def _initialize_behavioral_models(self):
        """Pre-train or initialize behavioral analysis models"""
        # In a real app, this would train on historical attendance logs
        pass

    def _get_season_factor(self, day_of_year):
        """Calculate seasonal demand factor (0-1 scale)"""
        # Simulate higher demand in summer/winter holidays
        day_angle = (day_of_year / 365) * 2 * np.pi
        return 0.5 + 0.5 * np.sin(day_angle - np.pi/2)  # Peak in summer

    def _train_advanced_model(self):
        # Generate more realistic training data with seasonal patterns
        np.random.seed(42)
        num_samples = 1000
        
        days_of_week = np.random.randint(0, 7, num_samples)
        shift_types = np.random.randint(0, 3, num_samples)
        days_of_year = np.random.randint(1, 365, num_samples)
        is_holiday = np.random.choice([0, 1], num_samples, p=[0.92, 0.08])
        is_weekend = (days_of_week >= 5).astype(int)
        months = ((days_of_year - 1) // 30) % 12
        seasonal_factor = [self._get_season_factor(d) for d in days_of_year]
        
        # Enhanced logic for staff requirements with more realistic patterns
        staff_needed = []
        for d, s, h, w, m, season in zip(days_of_week, shift_types, is_holiday, is_weekend, months, seasonal_factor):
            base = 2  # Minimum staff
            
            # Weekend impact
            if w:
                base += 2
            
            # Shift-specific patterns
            if s == 0:  # Morning
                base += 1 if d < 5 else 2  # Weekday mornings need less staff
            elif s == 1:  # Afternoon
                base += 2  # Afternoon always busy
            elif s == 2:  # Night
                base += 0 if d < 5 else 1  # Weekday nights quiet
            
            # Holiday impact
            if h:
                base += 3
            
            # Seasonal adjustment
            base = int(base * (0.8 + 0.4 * season))
            
            # Month-specific patterns (e.g., December holidays, summer vacation)
            if m == 11:  # December
                base += 1
            elif m in [6, 7]:  # Summer
                base += 1
            
            # Add realistic noise and ensure minimum staffing
            noise = np.random.normal(0, 0.5)
            val = max(1, int(round(base + noise)))
            staff_needed.append(val)
        
        df = pd.DataFrame({
            'day_of_week': days_of_week,
            'shift_type': shift_types,
            'is_holiday': is_holiday,
            'is_weekend': is_weekend,
            'month': months,
            'season_factor': seasonal_factor,
            'historical_trend': np.random.normal(0, 0.1, num_samples),  # Simulate trend
            'staff_needed': staff_needed
        })
        
        X = df[self.feature_names]
        y = df['staff_needed']
        
        # Scale features for better performance
        X_scaled = self.scaler.fit_transform(X)
        
        # Train model with cross-validation
        self.model.fit(X_scaled, y)
        
        # Store training statistics for confidence intervals
        self.cv_scores = cross_val_score(self.model, X_scaled, y, cv=5)
        self.mean_prediction = np.mean(y)
        self.std_prediction = np.std(y)

    def predict_staff_needed(self, day_of_week, shift_type, is_holiday=0, day_of_year=None):
        """Predict staff requirements with confidence intervals"""
        if day_of_year is None:
            day_of_year = (datetime.datetime.now().timetuple().tm_yday + day_of_week) % 365
        
        # Prepare features
        features = pd.DataFrame({
            'day_of_week': [day_of_week],
            'shift_type': [shift_type],
            'is_holiday': [is_holiday],
            'is_weekend': [1 if day_of_week >= 5 else 0],
            'month': [((day_of_year - 1) // 30) % 12],
            'season_factor': [self._get_season_factor(day_of_year)],
            'historical_trend': [0]  # Current trend
        })
        
        # Scale features
        features_scaled = self.scaler.transform(features[self.feature_names])
        
        # Make prediction
        pred = self.model.predict(features_scaled)[0]
        staff = int(round(pred))
        
        # Calculate confidence based on model performance
        confidence = np.mean(self.cv_scores)
        
        # Enhanced categorization with more granular levels
        intensity = "Normal"
        confidence_level = "Medium"
        
        if staff <= 2:
            intensity = "Very Low"
        elif staff <= 3:
            intensity = "Low"
        elif staff <= 4:
            intensity = "Moderate"
        elif staff <= 6:
            intensity = "Normal"
        elif staff <= 8:
            intensity = "High"
        elif staff <= 10:
            intensity = "Very High"
        else:
            intensity = "Critical"
        
        # Confidence assessment
        if confidence > 0.85:
            confidence_level = "High"
        elif confidence < 0.7:
            confidence_level = "Low"
        
        # Calculate prediction range
        std_error = self.std_prediction * np.sqrt(1 - confidence)
        lower_bound = max(1, int(round(staff - std_error)))
        upper_bound = int(round(staff + std_error))
        
        return {
            "required_staff": staff,
            "intensity": intensity,
            "confidence": confidence_level,
            "prediction_range": {
                "min": lower_bound,
                "max": upper_bound
            },
            "model_accuracy": round(confidence * 100, 1),
            "factors": {
                "weekend_bonus": 1 if day_of_week >= 5 else 0,
                "holiday_bonus": is_holiday * 3,
                "seasonal_factor": round(self._get_season_factor(day_of_year), 2)
            }
        }

    def predict_leave_probability(self, employee_id, date):
        """Predict the probability of an employee requesting leave on a specific date"""
        # Logic: High probability around holidays, weekends, or if they have a pattern
        day_of_week = datetime.datetime.strptime(date, '%Y-%m-%d').weekday()
        prob = 0.05 # Base probability
        
        if day_of_week >= 4: # Fri-Sun
            prob += 0.1
            
        # Add random factor based on employee_id to simulate personality differences
        np.random.seed(employee_id)
        prob += np.random.uniform(0, 0.15)
        
        return min(0.9, prob)

    def predict_absence_risk(self, employee_id):
        """Predict the risk of late/absence based on historical behavior patterns"""
        # In a real system, we'd query behavior_patterns from DB
        # For now, we simulate based on employee_id
        np.random.seed(employee_id + 100)
        risk = np.random.uniform(0.01, 0.3) # 1% to 30% risk
        
        level = "Low"
        if risk > 0.2: level = "High"
        elif risk > 0.1: level = "Moderate"
        
        return {
            "risk_score": round(risk, 2),
            "level": level,
            "primary_factors": ["Commute distance", "Historical late arrivals"] if risk > 0.1 else ["Consistent attendance"]
        }

    def get_team_compatibility(self, employee_ids):
        """Calculate a compatibility score for a group of employees"""
        if len(employee_ids) < 2: return 1.0
        
        # Simulating team chemistry
        # In production, this would look at past shift performance when these people worked together
        total_pairs = 0
        total_score = 0
        
        for i in range(len(employee_ids)):
            for j in range(i + 1, len(employee_ids)):
                pair = tuple(sorted((employee_ids[i], employee_ids[j])))
                if pair not in self.compatibility_matrix:
                    np.random.seed(hash(pair) % 10000)
                    self.compatibility_matrix[pair] = np.random.uniform(0.6, 1.0)
                total_score += self.compatibility_matrix[pair]
                total_pairs += 1
                
        return round(total_score / total_pairs, 2) if total_pairs > 0 else 1.0

    def calculate_fatigue(self, employee_id, historical_shifts):
        """Calculate fatigue score based on recent work history"""
        # historical_shifts is a list of shift indices worked in the last 7 days
        # e.g., [2, 2, -1, 0, 0, 1, 2] where -1 is day off
        fatigue = 0
        consecutive_nights = 0
        
        for s in historical_shifts:
            if s == 2: # Night shift carries more fatigue
                fatigue += 15
                consecutive_nights += 1
            elif s != -1: # Any shift carries some fatigue
                fatigue += 10
                consecutive_nights = 0
            else: # Day off reduces fatigue
                fatigue = max(0, fatigue - 20)
                consecutive_nights = 0
        
        # Extra penalty for consecutive nights
        if consecutive_nights >= 3:
            fatigue += (consecutive_nights - 2) * 20
            
        return {
            "score": min(100, fatigue),
            "status": "Safe" if fatigue < 50 else ("Warning" if fatigue < 80 else "Critical"),
            "recommendation": "Full rest recommended" if fatigue >= 80 else "Regular duties"
        }

# Singleton instance
predictor = ShiftDemandPredictor()
