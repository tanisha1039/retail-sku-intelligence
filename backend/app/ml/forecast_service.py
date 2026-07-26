import os
import sys
import pickle
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy.orm import Session

# Try importing Prophet
try:
    from prophet import Prophet
    PROPHET_AVAILABLE = True
except ImportError:
    PROPHET_AVAILABLE = False

from backend.app.database.connection import SessionLocal
from backend.app.models.models import Product, Sale, Forecast

# Directory to save models
MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
os.makedirs(MODEL_DIR, exist_ok=True)

class ForecastService:
    @staticmethod
    def train_and_forecast_sku(db: Session, sku_id: str, forecast_days: int = 90) -> pd.DataFrame:
        """
        Retrieves historical sales, trains Prophet model (or statistical fallback),
        and returns a dataframe with columns [ds, yhat] for the forecast period.
        """
        # Fetch sales history
        sales = db.query(Sale).filter(Sale.sku_id == sku_id).order_by(Sale.sale_date).all()
        if not sales or len(sales) < 5:
            # Fallback if no sales data: forecast flat demand based on average or default to 1 unit/day
            avg_demand = np.mean([s.units_sold for s in sales]) if sales else 2.0
            dates = [datetime.utcnow().date() + timedelta(days=i) for i in range(1, forecast_days + 1)]
            return pd.DataFrame({
                "ds": dates,
                "yhat": [max(0.1, float(avg_demand)) for _ in range(forecast_days)]
            })

        # Format data for Prophet
        df = pd.DataFrame([{
            "ds": pd.to_datetime(s.sale_date),
            "y": float(s.units_sold)
        } for s in sales])
        
        # Group by date to aggregate any multi-transaction sales per day
        df = df.groupby("ds", as_index=False)["y"].sum()

        model_path = os.path.join(MODEL_DIR, f"prophet_{sku_id}.pkl")
        
        if PROPHET_AVAILABLE:
            try:
                # Prophet model
                model = Prophet(
                    yearly_seasonality=True,
                    weekly_seasonality=True,
                    daily_seasonality=False,
                    interval_width=0.95
                )
                model.fit(df)
                
                # Save model
                with open(model_path, "wb") as f:
                    pickle.dump(model, f)
                    
                # Predict
                future = model.make_future_dataframe(periods=forecast_days, freq="D", include_history=False)
                forecast = model.predict(future)
                
                # Format output
                forecast_df = forecast[["ds", "yhat"]].copy()
                forecast_df["ds"] = forecast_df["ds"].dt.date
                forecast_df["yhat"] = forecast_df["yhat"].clip(lower=0.0) # avoid negative demand
                return forecast_df
            except Exception as e:
                print(f"Prophet training failed for SKU {sku_id}: {e}. Falling back to statistical modeling.")
        
        # --- STATISTICAL FALLBACK ENGINE ---
        # Robust Exponential Smoothing + Seasonality simulation
        return ForecastService._fallback_forecast(df, forecast_days, model_path)

    @staticmethod
    def _fallback_forecast(df: pd.DataFrame, forecast_days: int, model_path: str) -> pd.DataFrame:
        """
        Optimized statistical prediction when Prophet is unavailable or fails.
        Uses exponential moving average + weekly seasonality.
        """
        # Ensure sorted
        df = df.sort_values("ds")
        
        # Simple rolling parameters
        alpha = 0.2
        last_val = df["y"].iloc[-1]
        mean_val = df["y"].mean()
        
        # Calculate EMA
        ema = df["y"].ewm(alpha=alpha, adjust=False).mean().iloc[-1]
        
        # Calculate weekday multipliers (seasonality)
        df["weekday"] = df["ds"].dt.weekday
        weekday_multipliers = df.groupby("weekday")["y"].mean()
        overall_mean = df["y"].mean()
        if overall_mean > 0:
            weekday_multipliers = (weekday_multipliers / overall_mean).to_dict()
        else:
            weekday_multipliers = {w: 1.0 for w in range(7)}
            
        # Complete missing days in multiplier map
        for w in range(7):
            if w not in weekday_multipliers or np.isnan(weekday_multipliers[w]):
                weekday_multipliers[w] = 1.0

        # Run predictions
        forecast_dates = []
        predictions = []
        last_date = df["ds"].iloc[-1]
        
        # Store mock model parameters for loading later if needed
        model_params = {
            "ema": float(ema),
            "weekday_multipliers": weekday_multipliers,
            "mean_val": float(mean_val)
        }
        with open(model_path, "wb") as f:
            pickle.dump(model_params, f)
            
        for i in range(1, forecast_days + 1):
            future_date = last_date + timedelta(days=i)
            wday = future_date.weekday()
            wday_mult = weekday_multipliers.get(wday, 1.0)
            
            # Dampened trend
            prediction = (0.7 * ema + 0.3 * mean_val) * wday_mult
            
            forecast_dates.append(future_date.date())
            predictions.append(max(0.0, float(prediction)))
            
        return pd.DataFrame({
            "ds": forecast_dates,
            "yhat": predictions
        })

    @staticmethod
    def run_all_forecasts():
        """
        Loops through all products, predicts demand, and populates the forecasts table.
        """
        db = SessionLocal()
        try:
            print("Starting full SKU demand forecasting pipeline...")
            products = db.query(Product).all()
            
            # Clear old forecasts
            db.query(Forecast).delete()
            db.commit()
            
            forecast_records = []
            for product in products:
                # Generate a 90-day forecast
                forecast_df = ForecastService.train_and_forecast_sku(db, product.sku_id, forecast_days=90)
                
                for _, row in forecast_df.iterrows():
                    forecast_rec = Forecast(
                        sku_id=product.sku_id,
                        forecast_date=row["ds"],
                        predicted_demand=round(float(row["yhat"]), 2)
                    )
                    forecast_records.append(forecast_rec)
                    
                if len(forecast_records) >= 5000:
                    db.bulk_save_objects(forecast_records)
                    db.commit()
                    forecast_records = []
                    
            if forecast_records:
                db.bulk_save_objects(forecast_records)
                db.commit()
                
            print(f"Demand forecasting pipeline completed! Forecast records generated.")
        except Exception as e:
            db.rollback()
            print(f"Error running forecasts pipeline: {e}")
            raise e
        finally:
            db.close()
            
    @staticmethod
    def get_forecast_summary(db: Session, sku_id: str):
        """
        Retrieves sum of predicted demand for:
        - 7 days
        - 30 days
        - 90 days
        """
        today = datetime.utcnow().date()
        forecasts = db.query(Forecast).filter(
            Forecast.sku_id == sku_id,
            Forecast.forecast_date >= today
        ).order_by(Forecast.forecast_date).all()
        
        sum_7 = sum([f.predicted_demand for f in forecasts[:7]])
        sum_30 = sum([f.predicted_demand for f in forecasts[:30]])
        sum_90 = sum([f.predicted_demand for f in forecasts[:90]])
        
        # Fallbacks if forecasts are empty
        if not forecasts:
            return {"7d": 14.0, "30d": 60.0, "90d": 180.0}
            
        return {
            "7d": round(sum_7, 2),
            "30d": round(sum_30, 2),
            "90d": round(sum_90, 2)
        }
