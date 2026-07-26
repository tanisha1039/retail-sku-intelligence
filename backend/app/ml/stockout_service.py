import os
import sys
import pickle
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

# Try importing scikit-learn
try:
    from sklearn.ensemble import RandomForestClassifier
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

from backend.app.database.connection import SessionLocal
from backend.app.models.models import Product, Sale, Inventory, RiskPrediction, SKUHealth
from backend.app.ml.forecast_service import ForecastService

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "stockout_rf.pkl")
os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)

# Static Lead Times by Category
LEAD_TIMES = {
    "Electronics": 14,
    "Fashion": 21,
    "Grocery": 3,
    "Home": 18,
    "Beauty": 10
}

class StockoutService:
    @staticmethod
    def get_lead_time(category: str) -> int:
        return LEAD_TIMES.get(category, 7)

    @staticmethod
    def calculate_features(db: Session, product: Product) -> dict:
        """
        Extracts features for the prediction model.
        """
        sku_id = product.sku_id
        inventory = product.inventory
        current_stock = inventory.current_stock if inventory else 0
        
        # 30-day forecast demand
        forecast_metrics = ForecastService.get_forecast_summary(db, sku_id)
        forecast_demand = forecast_metrics["30d"]
        
        # Lead time based on category
        lead_time = StockoutService.get_lead_time(product.category)
        
        # Sales velocity (mean daily sales over last 30 active days)
        last_30_sales = db.query(Sale).filter(
            Sale.sku_id == sku_id
        ).order_by(Sale.sale_date.desc()).limit(30).all()
        
        sales_velocity = np.mean([s.units_sold for s in last_30_sales]) if last_30_sales else 0.0
        
        # Days of inventory
        if sales_velocity > 0:
            days_of_inventory = current_stock / sales_velocity
        else:
            days_of_inventory = current_stock / 0.1 # fallback
            
        return {
            "current_stock": current_stock,
            "forecast_demand": forecast_demand,
            "lead_time": lead_time,
            "sales_velocity": sales_velocity,
            "days_of_inventory": min(days_of_inventory, 365.0) # cap at 1 year
        }

    @staticmethod
    def train_model(db: Session):
        """
        Generates synthetic training set based on standard inventory logic,
        then trains a Random Forest Classifier to output calibrated probabilities.
        """
        products = db.query(Product).all()
        training_data = []
        
        for p in products:
            feats = StockoutService.calculate_features(db, p)
            # Define label
            # If days of inventory < lead_time -> High Risk (2)
            # If days of inventory < lead_time + 5 -> Medium Risk (1)
            # Else -> Low Risk (0)
            doi = feats["days_of_inventory"]
            lt = feats["lead_time"]
            
            if doi < lt:
                label = 2  # High Risk
            elif doi < lt + 7:
                label = 1  # Medium Risk
            else:
                label = 0  # Low Risk
                
            training_data.append({**feats, "label": label})
            
        df = pd.DataFrame(training_data)
        
        if len(df) < 10:
            return # not enough data
            
        X = df[["current_stock", "forecast_demand", "lead_time", "sales_velocity", "days_of_inventory"]]
        y = df["label"]
        
        if SKLEARN_AVAILABLE:
            try:
                rf = RandomForestClassifier(n_estimators=50, random_state=42)
                rf.fit(X, y)
                with open(MODEL_PATH, "wb") as f:
                    pickle.dump(rf, f)
                print("Random Forest Stockout Classifier trained and saved.")
                return rf
            except Exception as e:
                print(f"Error training Random Forest: {e}")
        return None

    @staticmethod
    def predict_stockout_risk(db: Session, product: Product) -> tuple:
        """
        Predicts stockout risk level and probability using RF or analytical fallback.
        Returns: (risk_level, probability)
        """
        feats = StockoutService.calculate_features(db, product)
        
        # Attempt to use RF model
        if SKLEARN_AVAILABLE and os.path.exists(MODEL_PATH):
            try:
                with open(MODEL_PATH, "rb") as f:
                    rf = pickle.load(f)
                
                features_vector = [[
                    feats["current_stock"],
                    feats["forecast_demand"],
                    feats["lead_time"],
                    feats["sales_velocity"],
                    feats["days_of_inventory"]
                ]]
                
                probs = rf.predict_proba(features_vector)[0] # probabilities for [0, 1, 2]
                high_prob = probs[2]
                medium_prob = probs[1]
                
                # Determine risk level based on highest probability or threshold
                stockout_prob = float(high_prob + medium_prob)
                if high_prob > 0.4:
                    return "HIGH", stockout_prob
                elif stockout_prob > 0.3:
                    return "MEDIUM", stockout_prob
                else:
                    return "LOW", stockout_prob
            except Exception as e:
                print(f"Random Forest prediction failed: {e}. Using fallback.")
                
        # --- ANALYTICAL FALLBACK ENGINE ---
        doi = feats["days_of_inventory"]
        lt = feats["lead_time"]
        
        if doi < lt:
            risk_level = "HIGH"
            # Probability scaled by how close we are to 0 stock
            prob = 0.7 + 0.3 * (1 - (doi / max(1, lt)))
        elif doi < lt + 7:
            risk_level = "MEDIUM"
            prob = 0.3 + 0.4 * (1 - ((doi - lt) / 7))
        else:
            risk_level = "LOW"
            prob = max(0.01, 0.29 * (lt / max(1, doi)))
            
        return risk_level, min(1.0, float(prob))

    @staticmethod
    def run_stockout_pipeline():
        """
        Runs stockout risk predictions for all SKUs and updates risk_predictions.
        Also overrides status to STOCKOUT RISK in sku_health if appropriate.
        """
        db = SessionLocal()
        try:
            print("Training Stockout Classifier...")
            StockoutService.train_model(db)
            
            print("Predicting stockout risks...")
            # Clear old records
            db.query(RiskPrediction).delete()
            
            products = db.query(Product).all()
            for p in products:
                risk_level, prob = StockoutService.predict_stockout_risk(db, p)
                
                # Store prediction
                pred = RiskPrediction(
                    sku_id=p.sku_id,
                    risk_level=risk_level,
                    stockout_probability=round(prob, 4)
                )
                db.add(pred)
                
                # If risk is HIGH, update health status to STOCKOUT RISK
                if risk_level == "HIGH":
                    health = db.query(SKUHealth).filter(SKUHealth.sku_id == p.sku_id).first()
                    # Only override if it's currently HEALTHY or UNDERSTOCK (we don't override OVERSTOCK or DEAD STOCK)
                    if health and health.status in ["HEALTHY", "UNDERSTOCK"]:
                        health.status = "STOCKOUT RISK"
                        
            db.commit()
            print("Stockout risk prediction pipeline completed successfully!")
        except Exception as e:
            db.rollback()
            print(f"Error in stockout pipeline: {e}")
            raise e
        finally:
            db.close()
