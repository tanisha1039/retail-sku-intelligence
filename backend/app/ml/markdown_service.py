import os
import sys
import pickle
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

# Try importing xgboost
try:
    import xgboost as xgb
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBOOST_AVAILABLE = False

from backend.app.database.connection import SessionLocal
from backend.app.models.models import Product, Sale, Inventory, MarkdownRecommendation, SKUHealth

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "markdown_xgb.pkl")
os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)

CATEGORY_MAP = {
    "Electronics": 0,
    "Fashion": 1,
    "Grocery": 2,
    "Home": 3,
    "Beauty": 4
}

class MarkdownService:
    @staticmethod
    def train_model(db: Session):
        """
        Gathers historical sale and promotion events to train an XGBoost model
        that predicts sales volume increase as a function of discount percentage and other features.
        """
        sales = db.query(Sale).all()
        if len(sales) < 50:
            return None # Not enough data
            
        data = []
        for s in sales:
            product = s.product
            if not product:
                continue
                
            # Find discount percentage
            orig_price = product.selling_price
            sold_price = s.selling_price
            discount = 0.0
            if orig_price > 0:
                discount = max(0.0, (orig_price - sold_price) / orig_price)
                
            data.append({
                "discount_percentage": discount,
                "month": s.sale_date.month,
                "category_code": CATEGORY_MAP.get(product.category, 0),
                "selling_price": orig_price,
                "units_sold": s.units_sold
            })
            
        df = pd.DataFrame(data)
        X = df[["discount_percentage", "month", "category_code", "selling_price"]]
        y = df["units_sold"]
        
        if XGBOOST_AVAILABLE:
            try:
                model = xgb.XGBRegressor(n_estimators=50, max_depth=4, learning_rate=0.1, random_state=42)
                model.fit(X, y)
                with open(MODEL_PATH, "wb") as f:
                    pickle.dump(model, f)
                print("XGBoost Markdown Regressor trained and saved successfully.")
                return model
            except Exception as e:
                print(f"XGBoost training failed: {e}. Using fallback analytical elasticity model.")
        return None

    @staticmethod
    def predict_units_sold(product: Product, discount: float, current_inventory: int) -> float:
        """
        Predicts expected units sold over next 30 days given a discount rate, using XGBoost or fallback.
        """
        month = pd.Timestamp.now().month
        cat_code = CATEGORY_MAP.get(product.category, 0)
        
        # Load XGBoost if available
        if XGBOOST_AVAILABLE and os.path.exists(MODEL_PATH):
            try:
                with open(MODEL_PATH, "rb") as f:
                    model = pickle.load(f)
                
                features = pd.DataFrame([{
                    "discount_percentage": discount,
                    "month": month,
                    "category_code": cat_code,
                    "selling_price": product.selling_price
                }])
                
                pred = float(model.predict(features)[0])
                # Scaling prediction by 30 days and capping at inventory
                expected_sales = max(1.0, pred * 30.0)
                return min(expected_sales, current_inventory)
            except Exception as e:
                print(f"XGBoost prediction failed: {e}. Falling back to analytical model.")
                
        # --- ANALYTICAL FALLBACK ENGINE (Price Elasticity of Demand) ---
        # Baseline monthly sales velocity estimation
        avg_units_per_month = 45.0 # baseline guess
        
        # Retail Elasticity coefficients (e.g. -1.5 for Grocery, -2.5 for Fashion)
        elasticities = {
            "Electronics": -2.0,
            "Fashion": -2.8,
            "Grocery": -1.2,
            "Home": -1.8,
            "Beauty": -2.2
        }
        beta = elasticities.get(product.category, -2.0)
        
        # Demand formula: Q_new = Q_baseline * (1 - Discount)^beta
        # Discount of 10% drops price to 0.9. Elasticity of -2 means (0.9)^-2 = 1.23x volume
        multiplier = (1.0 - discount) ** beta
        
        expected_sales = avg_units_per_month * multiplier
        return min(expected_sales, current_inventory)

    @staticmethod
    def optimize_markdowns():
        """
        Identifies all OVERSTOCK SKUs, simulates 5%, 10%, 15%, 20%, 25% discounts,
        and saves the one with the highest expected profit in markdown_recommendations.
        """
        db = SessionLocal()
        try:
            print("Training Markdown Regressor...")
            MarkdownService.train_model(db)
            
            print("Optimizing markdowns for overstocked products...")
            # Clear old markdown recommendations
            db.query(MarkdownRecommendation).delete()
            
            # Find overstocked products
            overstock_healths = db.query(SKUHealth).filter(SKUHealth.status == "OVERSTOCK").all()
            
            for health in overstock_healths:
                product = db.query(Product).filter(Product.sku_id == health.sku_id).first()
                if not product or not product.inventory:
                    continue
                    
                current_stock = product.inventory.current_stock
                cost_price = product.cost_price
                original_price = product.selling_price
                
                best_discount = 0.05
                best_profit = -999999.0
                best_revenue = 0.0
                best_units = 0
                
                # Simulate discount rates
                for d in [0.05, 0.10, 0.15, 0.20, 0.25]:
                    expected_units = int(np.round(MarkdownService.predict_units_sold(product, d, current_stock)))
                    discounted_price = original_price * (1.0 - d)
                    
                    revenue = expected_units * discounted_price
                    # Profit = units * (discounted_price - cost)
                    profit = expected_units * (discounted_price - cost_price)
                    
                    if profit > best_profit:
                        best_profit = profit
                        best_revenue = revenue
                        best_units = expected_units
                        best_discount = d
                        
                # Save markdown recommendation
                rec = MarkdownRecommendation(
                    sku_id=product.sku_id,
                    recommended_discount=round(best_discount, 2),
                    expected_units_sold=best_units,
                    expected_revenue=round(best_revenue, 2),
                    expected_profit=round(best_profit, 2)
                )
                db.add(rec)
                
            db.commit()
            print("Markdown optimization completed successfully!")
        except Exception as e:
            db.rollback()
            print(f"Error optimizing markdowns: {e}")
            raise e
        finally:
            db.close()
