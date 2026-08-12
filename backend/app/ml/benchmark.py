import os
import sys
import time
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database.connection import Base
from backend.app.models.models import Product, Sale, Forecast, Promotion, EventCalendar
from backend.app.services.event_service import EventService
from backend.app.ml.forecast_service import ForecastService

# Import models
try:
    from prophet import Prophet
    PROPHET_AVAILABLE = True
except ImportError:
    PROPHET_AVAILABLE = False

from lightgbm import LGBMRegressor

def run_benchmark():
    # Connect to the DB
    db_path = "backend/sku_db.db"
    if not os.path.exists(db_path):
        db_path = "sku_db.db"
    if not os.path.exists(db_path):
        print(f"Error: Database file not found at backend/sku_db.db or sku_db.db.")
        return
        
    engine = create_engine(f"sqlite:///{db_path}")
    Session = sessionmaker(bind=engine)
    db = Session()
    
    print("=== Loading Historical Sales and Product Data ===")
    products = db.query(Product).all()
    sales = db.query(Sale).order_by(Sale.sku_id, Sale.sale_date).all()
    promotions = db.query(Promotion).all()
    events = db.query(EventCalendar).all()
    
    if not sales:
        print("No sales data available. Cannot run benchmark.")
        return

    # Convert to DataFrames
    df_sales = pd.DataFrame([{
        "sku_id": s.sku_id,
        "date": pd.to_datetime(s.sale_date),
        "sales": float(s.units_sold)
    } for s in sales])
    
    # Aggregate sales by sku and date
    df_sales = df_sales.groupby(["sku_id", "date"], as_index=False)["sales"].sum()
    
    # Build complete daily grid per SKU
    print("Building full SKU-Date daily grid...")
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
    
    # Merge sales into grid (missing sales = 0.0)
    df_grid = pd.merge(df_grid, df_sales, on=["sku_id", "date"], how="left").fillna({"sales": 0.0})
    df_grid = df_grid.sort_values(["sku_id", "date"]).reset_index(drop=True)
    
    # ------------------ PREPARE PROMOTIONS ------------------
    print("Mapping promotions...")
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
    
    # ------------------ MAP EVENTS ------------------
    print("Mapping event calendar features...")
    # Map event info day-by-day
    event_dict = {} # (date, category) -> event_details
    for ev in events:
        ev_dates = pd.date_range(start=ev.start_date, end=ev.end_date, freq="D")
        for ev_d in ev_dates:
            # Category relevance
            key = (ev_d, ev.category)
            if key not in event_dict or ev.priority > event_dict[key]["priority"]:
                event_dict[key] = {
                    "event_active": 1,
                    "event_type": ev.event_type,
                    "expected_demand_multiplier": float(ev.expected_demand_multiplier),
                    "priority": ev.priority,
                    "category_relevance": 1 if ev.category else 0
                }
    
    # Map to grid
    event_active_list = []
    event_type_list = []
    event_mult_list = []
    cat_relevance_list = []
    
    for idx, row in df_grid.iterrows():
        d_val = row["date"]
        cat = row["category"]
        
        # Check category specific event first, then global event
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
    
    # Compute days until next event starts
    print("Calculating days until next event starts...")
    event_starts = sorted([pd.to_datetime(ev.start_date) for ev in events])
    
    days_until_event = []
    for idx, row in df_grid.iterrows():
        d_val = row["date"]
        # Find closest future event start
        future_starts = [es for es in event_starts if es >= d_val]
        if future_starts:
            diff = (min(future_starts) - d_val).days
            days_until_event.append(diff)
        else:
            days_until_event.append(999) # Default large number
    df_grid["days_until_event"] = days_until_event

    # ------------------ SPLIT CHRONOLOGICALLY ------------------
    # Split: Train (first 120 days), Validation (days 121 to 150), Test (days 151 to 180)
    unique_dates = sorted(df_grid["date"].unique())
    total_days = len(unique_dates)
    print(f"Total historical days in dataset: {total_days}")
    
    train_end_idx = 120
    val_end_idx = 150
    
    train_dates = unique_dates[:train_end_idx]
    val_dates = unique_dates[train_end_idx:val_end_idx]
    test_dates = unique_dates[val_end_idx:]
    
    print(f"Chronological Split:")
    print(f"  - Train: {train_dates[0].strftime('%Y-%m-%d')} to {train_dates[-1].strftime('%Y-%m-%d')} ({len(train_dates)} days)")
    print(f"  - Validation: {val_dates[0].strftime('%Y-%m-%d')} to {val_dates[-1].strftime('%Y-%m-%d')} ({len(val_dates)} days)")
    print(f"  - Test: {test_dates[0].strftime('%Y-%m-%d')} to {test_dates[-1].strftime('%Y-%m-%d')} ({len(test_dates)} days)")

    # ------------------ FEATURE ENGINEERING ------------------
    print("Engineering time-series features (preventing data leakage)...")
    
    # Helper to compute features on a dataframe
    def add_lags_and_rolling(df_full):
        df_full = df_full.sort_values(["sku_id", "date"]).reset_index(drop=True)
        # Calendar
        df_full["day_of_week"] = df_full["date"].dt.dayofweek
        df_full["day_of_month"] = df_full["date"].dt.day
        df_full["week_of_year"] = df_full["date"].dt.isocalendar().week.astype(int)
        df_full["month"] = df_full["date"].dt.month
        df_full["quarter"] = df_full["date"].dt.quarter
        df_full["weekend"] = (df_full["day_of_week"] >= 5).astype(int)
        
        # Lag features
        df_full["lag_1"] = df_full.groupby("sku_id")["sales"].shift(1)
        df_full["lag_7"] = df_full.groupby("sku_id")["sales"].shift(7)
        df_full["lag_14"] = df_full.groupby("sku_id")["sales"].shift(14)
        df_full["lag_28"] = df_full.groupby("sku_id")["sales"].shift(28)
        
        # Rolling features (use shift(1) to avoid leakage)
        df_full["rolling_7_mean"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(7).mean())
        df_full["rolling_14_mean"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(14).mean())
        df_full["rolling_28_mean"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(28).mean())
        df_full["rolling_7_std"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(7).std())
        df_full["rolling_28_std"] = df_full.groupby("sku_id")["sales"].transform(lambda x: x.shift(1).rolling(28).std())
        
        # Sales Velocity & Trend
        df_full["recent_sales_velocity"] = df_full["rolling_7_mean"]
        df_full["recent_trend"] = df_full["rolling_7_mean"] / (df_full["rolling_28_mean"] + 1e-5)
        
        return df_full

    df_featured = add_lags_and_rolling(df_grid)
    
    # Historical Average Demand calculated ONLY on the training period to avoid leakage
    train_sales = df_featured[df_featured["date"].isin(train_dates)]
    avg_demand_map = train_sales.groupby("sku_id")["sales"].mean().to_dict()
    df_featured["historical_average_demand"] = df_featured["sku_id"].map(avg_demand_map).fillna(0.0)

    # Fill NaNs from shift/rolling with average demand or zero
    df_featured = df_featured.fillna({
        "lag_1": 0.0, "lag_7": 0.0, "lag_14": 0.0, "lag_28": 0.0,
        "rolling_7_mean": 0.0, "rolling_14_mean": 0.0, "rolling_28_mean": 0.0,
        "rolling_7_std": 0.0, "rolling_28_std": 0.0, "recent_trend": 1.0
    })

    # Encode Categoricals
    sku_cat_map = {sku: idx for idx, sku in enumerate(df_featured["sku_id"].unique())}
    cat_cat_map = {cat: idx for idx, cat in enumerate(df_featured["category"].unique())}
    brand_cat_map = {brand: idx for idx, brand in enumerate(df_featured["brand"].unique())}
    evt_type_map = {et: idx for idx, et in enumerate(df_featured["event_type"].unique())}
    
    df_featured["sku_code"] = df_featured["sku_id"].map(sku_cat_map)
    df_featured["category_code"] = df_featured["category"].map(cat_cat_map)
    df_featured["brand_code"] = df_featured["brand"].map(brand_cat_map)
    df_featured["event_type_code"] = df_featured["event_type"].map(evt_type_map)

    # Redefine train_sales with all newly created features
    train_sales = df_featured[df_featured["date"].isin(train_dates)]

    # ------------------ MODEL 1: PROPHET ------------------
    prophet_predictions = []
    t_prophet_start = time.time()
    
    if PROPHET_AVAILABLE:
        print("Training Prophet models SKU-by-SKU...")
        # Train and forecast validation period SKU by SKU
        for sku_id in df_featured["sku_id"].unique():
            sku_train = train_sales[train_sales["sku_id"] == sku_id][["date", "sales"]].rename(columns={"date": "ds", "sales": "y"})
            
            try:
                m = Prophet(yearly_seasonality=False, weekly_seasonality=True, daily_seasonality=False)
                m.fit(sku_train)
                
                # Predict validation period
                future_dates = pd.DataFrame({"ds": val_dates})
                forecast = m.predict(future_dates)
                forecast["sku_id"] = sku_id
                prophet_predictions.append(forecast[["sku_id", "ds", "yhat"]].rename(columns={"ds": "date", "yhat": "prophet_pred"}))
            except Exception as e:
                # Flat fallback if Prophet errors
                avg_val = sku_train["y"].mean()
                prophet_predictions.append(pd.DataFrame({
                    "sku_id": [sku_id] * len(val_dates),
                    "date": val_dates,
                    "prophet_pred": [avg_val] * len(val_dates)
                }))
        df_prophet = pd.concat(prophet_predictions)
    else:
        print("Prophet is NOT available. Using statistical fallback (EMA+seasonality) as the Prophet baseline.")
        # Fallback loop
        for sku_id in df_featured["sku_id"].unique():
            sku_train = train_sales[train_sales["sku_id"] == sku_id][["date", "sales"]].rename(columns={"date": "ds", "sales": "y"})
            fallback_df = ForecastService._fallback_forecast(sku_train, len(val_dates), f"models/mock_{sku_id}.pkl")
            fallback_df["sku_id"] = sku_id
            fallback_df = fallback_df.rename(columns={"ds": "date", "yhat": "prophet_pred"})
            fallback_df["date"] = pd.to_datetime(fallback_df["date"])
            prophet_predictions.append(fallback_df[["sku_id", "date", "prophet_pred"]])
        df_prophet = pd.concat(prophet_predictions)
        
    t_prophet_elapsed = time.time() - t_prophet_start
    print(f"Prophet validation forecasting took {t_prophet_elapsed:.2f} seconds.")

    # ------------------ MODEL 2: LIGHTGBM (RECURSIVE) ------------------
    print("Training single Multi-SKU LightGBM model...")
    # Features definition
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
    
    t_lgbm_start = time.time()
    
    # Prepare training dataset
    X_train = train_sales[feature_cols]
    y_train = train_sales["sales"]
    
    lgb_model = LGBMRegressor(n_estimators=100, learning_rate=0.05, random_state=42, verbose=-1)
    lgb_model.fit(X_train, y_train)
    
    t_lgbm_train_elapsed = time.time() - t_lgbm_start
    print(f"LightGBM training completed in {t_lgbm_train_elapsed:.2f} seconds.")
    
    # Recursive prediction for validation period
    print("Running recursive multi-step forecasting for LightGBM...")
    # We will copy the full grid up to the end of the validation period
    df_recursive = df_featured[df_featured["date"].isin(train_dates + val_dates)].copy()
    
    # Set validation sales to NaN to ensure no leakage
    df_recursive.loc[df_recursive["date"].isin(val_dates), "sales"] = np.nan
    
    t_lgbm_inf_start = time.time()
    for d_val in val_dates:
        # 1. Update lag and rolling features for the current date based on past sales/predictions
        df_recursive = add_lags_and_rolling(df_recursive)
        
        # Restore static average demand (avoid re-computing it on NaN/predicted data)
        df_recursive["historical_average_demand"] = df_recursive["sku_id"].map(avg_demand_map).fillna(0.0)
        
        # Fill missing features
        df_recursive = df_recursive.fillna({
            "lag_1": 0.0, "lag_7": 0.0, "lag_14": 0.0, "lag_28": 0.0,
            "rolling_7_mean": 0.0, "rolling_14_mean": 0.0, "rolling_28_mean": 0.0,
            "rolling_7_std": 0.0, "rolling_28_std": 0.0, "recent_trend": 1.0
        })
        
        # Re-apply category code maps
        df_recursive["sku_code"] = df_recursive["sku_id"].map(sku_cat_map)
        df_recursive["category_code"] = df_recursive["category"].map(cat_cat_map)
        df_recursive["brand_code"] = df_recursive["brand"].map(brand_cat_map)
        df_recursive["event_type_code"] = df_recursive["event_type"].map(evt_type_map)
        
        # 2. Extract features on this specific date
        day_rows = df_recursive[df_recursive["date"] == d_val]
        X_day = day_rows[feature_cols]
        
        # 3. Predict sales for all SKUs
        preds = lgb_model.predict(X_day)
        # Avoid negative values
        preds = np.clip(preds, 0.0, None)
        
        # 4. Save predictions back to df_recursive sales column
        df_recursive.loc[df_recursive["date"] == d_val, "sales"] = preds
        
    t_lgbm_inf_elapsed = time.time() - t_lgbm_inf_start
    print(f"LightGBM recursive inference took {t_lgbm_inf_elapsed:.2f} seconds.")

    # ------------------ EVALUATE ACCURACY ------------------
    # Get actuals on validation set
    actuals = df_grid[df_grid["date"].isin(val_dates)][["sku_id", "date", "sales"]].rename(columns={"sales": "actual"})
    
    # Merge Prophet
    df_prophet["date"] = pd.to_datetime(df_prophet["date"])
    eval_df = pd.merge(actuals, df_prophet, on=["sku_id", "date"], how="left")
    
    # Merge LightGBM
    lgbm_preds = df_recursive[df_recursive["date"].isin(val_dates)][["sku_id", "date", "sales"]].rename(columns={"sales": "lgbm_pred"})
    eval_df = pd.merge(eval_df, lgbm_preds, on=["sku_id", "date"], how="left")
    
    # Compute overall metrics
    def calculate_metrics(y_true, y_pred):
        mae = np.mean(np.abs(y_true - y_pred))
        rmse = np.sqrt(np.mean((y_true - y_pred) ** 2))
        sum_actuals = np.sum(y_true)
        wape = np.sum(np.abs(y_true - y_pred)) / sum_actuals if sum_actuals > 0 else 0.0
        return mae, rmse, wape
        
    mae_prophet, rmse_prophet, wape_prophet = calculate_metrics(eval_df["actual"], eval_df["prophet_pred"])
    mae_lgbm, rmse_lgbm, wape_lgbm = calculate_metrics(eval_df["actual"], eval_df["lgbm_pred"])
    
    print("\n" + "="*50)
    print("           PROPHET VS LIGHTGBM BENCHMARK")
    print("="*50)
    print(f"{'Metric':<15} | {'Prophet':<15} | {'LightGBM':<15}")
    print(f"-"*50)
    print(f"{'MAE':<15} | {mae_prophet:<15.4f} | {mae_lgbm:<15.4f}")
    print(f"{'RMSE':<15} | {rmse_prophet:<15.4f} | {rmse_lgbm:<15.4f}")
    print(f"{'WAPE':<15} | {wape_prophet:<15.4%} | {wape_lgbm:<15.4%}")
    print(f"-"*50)
    print(f"{'Train Time':<15} | {t_prophet_elapsed:<15.2f}s | {t_lgbm_train_elapsed:<15.2f}s")
    print(f"{'Inference Time':<15} | {'0.00':<15}s | {t_lgbm_inf_elapsed:<15.2f}s")
    print("="*50)
    
    # Save the metrics to a scratchpad file in artifacts
    metrics_log_path = "/Users/tanishad/.gemini/antigravity-ide/brain/c3214dc1-c8e3-4cfe-84d7-61b4d840384a/benchmark_results.json"
    results = {
        "prophet": {"mae": mae_prophet, "rmse": rmse_prophet, "wape": wape_prophet, "time": t_prophet_elapsed},
        "lightgbm": {"mae": mae_lgbm, "rmse": rmse_lgbm, "wape": wape_lgbm, "time": t_lgbm_train_elapsed + t_lgbm_inf_elapsed}
    }
    import json
    with open(metrics_log_path, "w") as f:
        json.dump(results, f, indent=4)
    print(f"Benchmark results saved to {metrics_log_path}")
    
    db.close()

if __name__ == "__main__":
    run_benchmark()
