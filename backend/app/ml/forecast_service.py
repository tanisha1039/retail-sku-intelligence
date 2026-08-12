import os
import sys
import pickle
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy.orm import Session

from backend.app.database.connection import SessionLocal
from backend.app.models.models import Product, Sale, Forecast, Promotion, EventCalendar
from backend.app.services.event_service import EventService

from lightgbm import LGBMRegressor

# Directory to save models
MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
os.makedirs(MODEL_DIR, exist_ok=True)

MODEL_PATH = os.path.join(MODEL_DIR, "lgbm_model.pkl")
MAPPINGS_PATH = os.path.join(MODEL_DIR, "lgbm_mappings.pkl")

class ForecastService:
    @staticmethod
    def _add_lags_and_rolling(df_full):
        """
        Computes lags and rolling statistics on the daily grid per SKU.
        Shifts are applied by 1 to prevent data leakage.
        """
        df_full = df_full.sort_values(["sku_id", "date"]).reset_index(drop=True)
        
        # Calendar features
        df_full["day_of_week"] = df_full["date"].dt.dayofweek
        df_full["day_of_month"] = df_full["date"].dt.day
        df_full["week_of_year"] = df_full["date"].dt.isocalendar().week.astype(int)
        df_full["month"] = df_full["date"].dt.month
        df_full["quarter"] = df_full["date"].dt.quarter
        df_full["weekend"] = (df_full["day_of_week"] >= 5).astype(int)
        
        # Lags
        df_full["lag_1"] = df_full.groupby("sku_id")["sales"].shift(1)
        df_full["lag_7"] = df_full.groupby("sku_id")["sales"].shift(7)
        df_full["lag_14"] = df_full.groupby("sku_id")["sales"].shift(14)
        df_full["lag_28"] = df_full.groupby("sku_id")["sales"].shift(28)
        
        # Rolling stats
        df_full["rolling_7_mean"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(7).mean())
        df_full["rolling_14_mean"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(14).mean())
        df_full["rolling_28_mean"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(28).mean())
        df_full["rolling_7_std"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(7).std())
        df_full["rolling_28_std"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(28).std())
        
        # Velocity and Trend
        df_full["recent_sales_velocity"] = df_full["rolling_7_mean"]
        df_full["recent_trend"] = df_full["rolling_7_mean"] / (df_full["rolling_28_mean"] + 1e-5)
        
        return df_full

    @staticmethod
    def _prepare_grid_data(db: Session):
        """
        Loads all sales, promotions, and events, and constructs the daily grid.
        """
        products = db.query(Product).all()
        sales = db.query(Sale).order_by(Sale.sku_id, Sale.sale_date).all()
        promotions = db.query(Promotion).all()
        events = db.query(EventCalendar).all()
        
        if not sales:
            return pd.DataFrame(), {}, []
            
        # Convert sales to DataFrame
        df_sales = pd.DataFrame([{
            "sku_id": s.sku_id,
            "date": pd.to_datetime(s.sale_date),
            "sales": float(s.units_sold)
        } for s in sales])
        
        # Aggregate daily
        df_sales = df_sales.groupby(["sku_id", "date"], as_index=False)["sales"].sum()
        
        # Build daily grid per SKU
        min_date = df_sales["date"].min()
        max_date = df_sales["date"].max()
        all_dates = pd.date_range(start=min_date, end=max_date, freq="D")
        
        grid_records = []
        for p in products:
            for d in all_dates:
                grid_records.append({
                    "sku_id": p.sku_id,
                    "date": d,
                    "category": p.category,
                    "brand": p.brand,
                    "cost_price": float(p.cost_price),
                    "selling_price": float(p.selling_price)
                })
        df_grid = pd.DataFrame(grid_records)
        
        # Merge sales
        df_grid = pd.merge(df_grid, df_sales, on=["sku_id", "date"], how="left").fillna({"sales": 0.0})
        df_grid = df_grid.sort_values(["sku_id", "date"]).reset_index(drop=True)
        
        # 1. Map Promotions
        promo_records = []
        for pr in promotions:
            p_dates = pd.date_range(start=pr.start_date, end=pr.end_date, freq="D")
            for pd_val in p_dates:
                promo_records.append({
                    "sku_id": pr.sku_id,
                    "date": pd_val,
                    "discount_percentage": float(pr.discount_percentage)
                })
        if promo_records:
            df_promos = pd.DataFrame(promo_records).groupby(["sku_id", "date"], as_index=False)["discount_percentage"].max()
            df_grid = pd.merge(df_grid, df_promos, on=["sku_id", "date"], how="left").fillna({"discount_percentage": 0.0})
        else:
            df_grid["discount_percentage"] = 0.0
        df_grid["promotion_active"] = (df_grid["discount_percentage"] > 0.0).astype(int)
        
        # 2. Map Events
        event_dict = {}
        for ev in events:
            ev_dates = pd.date_range(start=ev.start_date, end=ev.end_date, freq="D")
            for ev_d in ev_dates:
                key = (ev_d, ev.category)
                if key not in event_dict or ev.priority > event_dict[key]["priority"]:
                    event_dict[key] = {
                        "event_active": 1,
                        "event_type": ev.event_type,
                        "expected_demand_multiplier": float(ev.expected_demand_multiplier),
                        "priority": ev.priority,
                        "category_relevance": 1 if ev.category else 0
                    }
        
        event_active_list = []
        event_type_list = []
        event_mult_list = []
        cat_relevance_list = []
        
        for idx, row in df_grid.iterrows():
            d_val = row["date"]
            cat = row["category"]
            evt = event_dict.get((d_val, cat)) or event_dict.get((d_val, None))
            if evt:
                event_active_list.append(1)
                event_type_list.append(evt["event_type"])
                event_mult_list.append(evt["expected_demand_multiplier"])
                cat_relevance_list.append(evt["category_relevance"])
            else:
                event_active_list.append(0)
                event_type_list.append("None")
                event_mult_list.append(1.0)
                cat_relevance_list.append(0)
                
        df_grid["event_active"] = event_active_list
        df_grid["event_type"] = event_type_list
        df_grid["event_demand_multiplier"] = event_mult_list
        df_grid["category_relevance"] = cat_relevance_list
        
        # Days until event
        event_starts = sorted([pd.to_datetime(ev.start_date) for ev in events])
        days_until_event = []
        for idx, row in df_grid.iterrows():
            d_val = row["date"]
            future_starts = [es for es in event_starts if es >= d_val]
            if future_starts:
                diff = (min(future_starts) - d_val).days
                days_until_event.append(diff)
            else:
                days_until_event.append(999)
        df_grid["days_until_event"] = days_until_event
        
        return df_grid, event_starts

    @staticmethod
    def train_and_forecast_sku(db: Session, sku_id: str, forecast_days: int = 90) -> pd.DataFrame:
        """
        Backward compatibility wrapper that loads the saved LightGBM model
        and slices forecasts for the requested SKU.
        """
        # If model doesn't exist, trigger training first
        if not os.path.exists(MODEL_PATH) or not os.path.exists(MAPPINGS_PATH):
            print("Model/Mappings not found. Training LightGBM first...")
            ForecastService.run_all_forecasts()
            
        today = datetime.utcnow().date()
        forecasts = db.query(Forecast).filter(
            Forecast.sku_id == sku_id,
            Forecast.forecast_date >= today
        ).order_by(Forecast.forecast_date).limit(forecast_days).all()
        
        if forecasts:
            return pd.DataFrame({
                "ds": [f.forecast_date for f in forecasts],
                "yhat": [f.predicted_demand for f in forecasts]
            })
            
        # Fallback if DB is empty
        dates = [today + timedelta(days=i) for i in range(1, forecast_days + 1)]
        return pd.DataFrame({
            "ds": dates,
            "yhat": [2.0 for _ in range(forecast_days)]
        })

    @staticmethod
    def run_all_forecasts():
        """
        Retrieves all historical data, engineers time-series features,
        trains a unified LightGBM model, and recursively forecasts 90 days.
        """
        db = SessionLocal()
        try:
            print("Starting full Multi-SKU LightGBM demand forecasting pipeline...")
            
            # 1. Load historical daily grid
            df_grid, event_starts = ForecastService._prepare_grid_data(db)
            if df_grid.empty:
                print("No sales data available. Aborting forecasting.")
                return
                
            # 2. Add lag and rolling features
            df_featured = ForecastService._add_lags_and_rolling(df_grid)
            
            # Compute historical average demand (strictly on sales history)
            avg_demand_map = df_featured.groupby("sku_id")["sales"].mean().to_dict()
            df_featured["historical_average_demand"] = df_featured["sku_id"].map(avg_demand_map).fillna(0.0)
            
            # Fill NaNs
            df_featured = df_featured.fillna({
                "lag_1": 0.0, "lag_7": 0.0, "lag_14": 0.0, "lag_28": 0.0,
                "rolling_7_mean": 0.0, "rolling_14_mean": 0.0, "rolling_28_mean": 0.0,
                "rolling_7_std": 0.0, "rolling_28_std": 0.0, "recent_trend": 1.0
            })
            
            # Encode categoricals and save mappings
            sku_cat_map = {sku: idx for idx, sku in enumerate(df_featured["sku_id"].unique())}
            cat_cat_map = {cat: idx for idx, cat in enumerate(df_featured["category"].unique())}
            brand_cat_map = {brand: idx for idx, brand in enumerate(df_featured["brand"].unique())}
            evt_type_map = {et: idx for idx, et in enumerate(df_featured["event_type"].unique())}
            
            df_featured["sku_code"] = df_featured["sku_id"].map(sku_cat_map)
            df_featured["category_code"] = df_featured["category"].map(cat_cat_map)
            df_featured["brand_code"] = df_featured["brand"].map(brand_cat_map)
            df_featured["event_type_code"] = df_featured["event_type"].map(evt_type_map)
            
            # Save mappings for inference
            mappings = {
                "avg_demand_map": avg_demand_map,
                "sku_cat_map": sku_cat_map,
                "cat_cat_map": cat_cat_map,
                "brand_cat_map": brand_cat_map,
                "evt_type_map": evt_type_map,
                "event_starts": event_starts
            }
            with open(MAPPINGS_PATH, "wb") as f:
                pickle.dump(mappings, f)
                
            # Define features list
            feature_cols = [
                "sku_code", "category_code", "brand_code", "cost_price", "selling_price",
                "day_of_week", "day_of_month", "week_of_year", "month", "quarter", "weekend",
                "lag_1", "lag_7", "lag_14", "lag_28",
                "rolling_7_mean", "rolling_14_mean", "rolling_28_mean",
                "rolling_7_std", "rolling_28_std",
                "recent_sales_velocity", "recent_trend", "historical_average_demand",
                "discount_percentage", "promotion_active",
                "event_active", "event_type_code", "event_demand_multiplier", "category_relevance", "days_until_event"
            ]
            
            # 3. Train LGBMRegressor
            X = df_featured[feature_cols]
            y = df_featured["sales"]
            
            lgb_model = LGBMRegressor(n_estimators=100, learning_rate=0.05, random_state=42, verbose=-1)
            lgb_model.fit(X, y)
            
            # Save trained model
            with open(MODEL_PATH, "wb") as f:
                pickle.dump(lgb_model, f)
            print("LightGBM model and mappings saved successfully.")
            
            # 4. Generate 90-day future forecasts using recursive multi-step forecasting
            print("Generating 90-day recursive forecasts...")
            max_hist_date = df_grid["date"].max()
            forecast_days = 90
            future_dates = pd.date_range(start=max_hist_date + timedelta(days=1), periods=forecast_days, freq="D")
            
            # Build future grid
            future_records = []
            products = db.query(Product).all()
            promotions = db.query(Promotion).all()
            events = db.query(EventCalendar).all()
            
            for p in products:
                for d in future_dates:
                    future_records.append({
                        "sku_id": p.sku_id,
                        "date": d,
                        "category": p.category,
                        "brand": p.brand,
                        "cost_price": float(p.cost_price),
                        "selling_price": float(p.selling_price),
                        "sales": np.nan # placeholder for predictions
                    })
            df_future = pd.DataFrame(future_records)
            
            # Promotions mapping for future
            promo_records = []
            for pr in promotions:
                p_dates = pd.date_range(start=pr.start_date, end=pr.end_date, freq="D")
                for pd_val in p_dates:
                    if pd_val in future_dates:
                        promo_records.append({
                            "sku_id": pr.sku_id,
                            "date": pd_val,
                            "discount_percentage": float(pr.discount_percentage)
                        })
            if promo_records:
                df_future_promos = pd.DataFrame(promo_records).groupby(["sku_id", "date"], as_index=False)["discount_percentage"].max()
                df_future = pd.merge(df_future, df_future_promos, on=["sku_id", "date"], how="left").fillna({"discount_percentage": 0.0})
            else:
                df_future["discount_percentage"] = 0.0
            df_future["promotion_active"] = (df_future["discount_percentage"] > 0.0).astype(int)
            
            # Events mapping for future
            event_dict = {}
            for ev in events:
                ev_dates = pd.date_range(start=ev.start_date, end=ev.end_date, freq="D")
                for ev_d in ev_dates:
                    if ev_d in future_dates:
                        key = (ev_d, ev.category)
                        if key not in event_dict or ev.priority > event_dict[key]["priority"]:
                            event_dict[key] = {
                                "event_active": 1,
                                "event_type": ev.event_type,
                                "expected_demand_multiplier": float(ev.expected_demand_multiplier),
                                "priority": ev.priority,
                                "category_relevance": 1 if ev.category else 0
                            }
            
            event_active_list = []
            event_type_list = []
            event_mult_list = []
            cat_relevance_list = []
            
            for idx, row in df_future.iterrows():
                d_val = row["date"]
                cat = row["category"]
                evt = event_dict.get((d_val, cat)) or event_dict.get((d_val, None))
                if evt:
                    event_active_list.append(1)
                    event_type_list.append(evt["event_type"])
                    event_mult_list.append(evt["expected_demand_multiplier"])
                    cat_relevance_list.append(evt["category_relevance"])
                else:
                    event_active_list.append(0)
                    event_type_list.append("None")
                    event_mult_list.append(1.0)
                    cat_relevance_list.append(0)
                    
            df_future["event_active"] = event_active_list
            df_future["event_type"] = event_type_list
            df_future["event_demand_multiplier"] = event_mult_list
            df_future["category_relevance"] = cat_relevance_list
            
            # Days until event
            days_until_event = []
            for idx, row in df_future.iterrows():
                d_val = row["date"]
                future_starts = [es for es in event_starts if es >= d_val]
                if future_starts:
                    diff = (min(future_starts) - d_val).days
                    days_until_event.append(diff)
                else:
                    days_until_event.append(999)
            df_future["days_until_event"] = days_until_event
            
            # Concatenate history and future to calculate recursive lags
            df_full = pd.concat([df_featured.drop(columns=["sku_code", "category_code", "brand_code", "event_type_code"]), df_future], ignore_index=True)
            df_full = df_full.sort_values(["sku_id", "date"]).reset_index(drop=True)
            
            # Run recursive predictions day-by-day
            for d_val in future_dates:
                # Update lag and rolling statistics
                df_full = ForecastService._add_lags_and_rolling(df_full)
                df_full["historical_average_demand"] = df_full["sku_id"].map(avg_demand_map).fillna(0.0)
                
                # Fill missing
                df_full = df_full.fillna({
                    "lag_1": 0.0, "lag_7": 0.0, "lag_14": 0.0, "lag_28": 0.0,
                    "rolling_7_mean": 0.0, "rolling_14_mean": 0.0, "rolling_28_mean": 0.0,
                    "rolling_7_std": 0.0, "rolling_28_std": 0.0, "recent_trend": 1.0
                })
                
                # Re-apply category code maps
                df_full["sku_code"] = df_full["sku_id"].map(sku_cat_map)
                df_full["category_code"] = df_full["category"].map(cat_cat_map)
                df_full["brand_code"] = df_full["brand"].map(brand_cat_map)
                df_full["event_type_code"] = df_full["event_type"].map(evt_type_map)
                
                # Slice current date rows and predict
                day_rows = df_full[df_full["date"] == d_val]
                X_day = day_rows[feature_cols]
                preds = lgb_model.predict(X_day)
                preds = np.clip(preds, 0.0, None)
                
                # Save predictions
                df_full.loc[df_full["date"] == d_val, "sales"] = preds

            # 5. Save Forecast records to Database
            print("Populating forecasts table...")
            db.query(Forecast).delete()
            db.commit()
            
            future_predictions = df_full[df_full["date"].isin(future_dates)]
            forecast_records = []
            generated_at = datetime.utcnow()
            
            for idx, row in future_predictions.iterrows():
                pred_sales = float(row["sales"])
                event_mult = float(row["event_demand_multiplier"])
                adjusted_sales = pred_sales * event_mult
                
                forecast_records.append(Forecast(
                    sku_id=row["sku_id"],
                    forecast_date=row["date"].date(),
                    predicted_demand=round(pred_sales, 2),
                    event_adjusted_predicted_demand=round(adjusted_sales, 2),
                    model_name="LightGBM",
                    model_version="4.7.0",
                    generated_at=generated_at
                ))
                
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
        - 7 days (normal and event-adjusted)
        - 30 days (normal and event-adjusted)
        - 90 days (normal and event-adjusted)
        """
        today = datetime.utcnow().date()
        forecasts = db.query(Forecast).filter(
            Forecast.sku_id == sku_id,
            Forecast.forecast_date >= today
        ).order_by(Forecast.forecast_date).all()
        
        # Fallbacks if forecasts are empty
        if not forecasts:
            return {
                "7d": 14.0, "30d": 60.0, "90d": 180.0,
                "event_adjusted_7d": 14.0, "event_adjusted_30d": 60.0, "event_adjusted_90d": 180.0
            }
            
        sum_7 = sum([f.predicted_demand for f in forecasts[:7]])
        sum_30 = sum([f.predicted_demand for f in forecasts[:30]])
        sum_90 = sum([f.predicted_demand for f in forecasts[:90]])
        
        sum_adj_7 = sum([(f.event_adjusted_predicted_demand or f.predicted_demand) for f in forecasts[:7]])
        sum_adj_30 = sum([(f.event_adjusted_predicted_demand or f.predicted_demand) for f in forecasts[:30]])
        sum_adj_90 = sum([(f.event_adjusted_predicted_demand or f.predicted_demand) for f in forecasts[:90]])
        
        return {
            "7d": round(sum_7, 2),
            "30d": round(sum_30, 2),
            "90d": round(sum_90, 2),
            "event_adjusted_7d": round(sum_adj_7, 2),
            "event_adjusted_30d": round(sum_adj_30, 2),
            "event_adjusted_90d": round(sum_adj_90, 2)
        }
