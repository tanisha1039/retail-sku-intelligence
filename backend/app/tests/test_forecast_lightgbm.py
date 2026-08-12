import os
import tempfile
import numpy as np
import pandas as pd
import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database.connection import Base
from backend.app.models.models import (
    Product, Inventory, Sale, Forecast, Promotion, EventCalendar,
    SKUHealth, SKUDecision, RiskPrediction, MarkdownRecommendation
)
from backend.app.ml.forecast_service import ForecastService
from backend.app.ml.decision_engine import DecisionEngine
from backend.app.ml.inventory_health_service import InventoryHealthService
from backend.app.ml.reorder_service import ReorderService

@pytest.fixture(scope="module")
def test_db():
    # Setup a temp SQLite database for unit tests
    temp_db_fd, temp_db_path = tempfile.mkstemp()
    engine = create_engine(f"sqlite:///{temp_db_path}")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()

    # Seed products
    p1 = Product(sku_id="TEST-0001", sku_name="Test Widget 1", category="Electronics", brand="BrandA", cost_price=10.0, selling_price=20.0)
    p2 = Product(sku_id="TEST-0002", sku_name="Test Widget 2", category="Fashion", brand="BrandB", cost_price=15.0, selling_price=30.0)
    db.add_all([p1, p2])
    db.commit()

    # Seed inventory
    i1 = Inventory(sku_id="TEST-0001", current_stock=50, warehouse_stock=100)
    i2 = Inventory(sku_id="TEST-0002", current_stock=10, warehouse_stock=20)
    db.add_all([i1, i2])
    db.commit()

    # Seed risk prediction
    r1 = RiskPrediction(sku_id="TEST-0001", risk_level="LOW", stockout_probability=0.1)
    r2 = RiskPrediction(sku_id="TEST-0002", risk_level="HIGH", stockout_probability=0.8)
    db.add_all([r1, r2])
    db.commit()

    # Seed sales history (100 days)
    today = datetime.utcnow().date()
    sales = []
    for i in range(100):
        sale_date = today - timedelta(days=i)
        # Add some seasonality/variance
        units_1 = 5 if sale_date.weekday() >= 5 else 2
        units_2 = 10 if sale_date.weekday() >= 5 else 4
        
        sales.append(Sale(sku_id="TEST-0001", sale_date=sale_date, units_sold=units_1, revenue=units_1*20.0, selling_price=20.0))
        sales.append(Sale(sku_id="TEST-0002", sale_date=sale_date, units_sold=units_2, revenue=units_2*30.0, selling_price=30.0))
    db.add_all(sales)
    db.commit()

    # Seed promotions
    promo1 = Promotion(sku_id="TEST-0001", discount_percentage=0.1, start_date=today + timedelta(days=5), end_date=today + timedelta(days=10))
    db.add(promo1)
    db.commit()

    # Seed events
    ev1 = EventCalendar(event_name="Test Event", event_type="PROMOTION", category="Electronics", start_date=today + timedelta(days=15), end_date=today + timedelta(days=20), expected_demand_multiplier=2.5, priority=3)
    db.add(ev1)
    db.commit()

    yield db

    db.close()
    os.close(temp_db_fd)
    os.unlink(temp_db_path)

def test_feature_generation_and_no_leakage(test_db):
    # 1. Verify grid construction
    df_grid, event_starts = ForecastService._prepare_grid_data(test_db)
    assert not df_grid.empty
    assert "sales" in df_grid.columns
    assert "promotion_active" in df_grid.columns
    assert "event_active" in df_grid.columns
    
    # 2. Verify time-series features
    df_featured = ForecastService._add_lags_and_rolling(df_grid)
    
    # Check that lag and rolling columns exist
    cols = ["lag_1", "lag_7", "lag_14", "lag_28", "rolling_7_mean", "rolling_14_mean", "rolling_28_mean", "rolling_7_std", "rolling_28_std"]
    for c in cols:
        assert c in df_featured.columns

    # 3. Assert no data leakage: check that lag_1 for date T is equal to sales on T-1
    df_featured = df_featured.sort_values(["sku_id", "date"]).reset_index(drop=True)
    for i in range(1, len(df_featured)):
        if df_featured.loc[i, "sku_id"] == df_featured.loc[i - 1, "sku_id"]:
            prev_sales = df_featured.loc[i - 1, "sales"]
            curr_lag = df_featured.loc[i, "lag_1"]
            if not np.isnan(curr_lag):
                assert curr_lag == prev_sales

def test_lightgbm_training_and_persistence(test_db):
    # 1. Run training pipeline (mocks SessionLocal in forecast_service.py)
    # We temporarily monkeypatch SessionLocal to point to our test database
    import backend.app.ml.forecast_service as fs_module
    old_session_local = fs_module.SessionLocal
    fs_module.SessionLocal = lambda: test_db
    
    try:
        ForecastService.run_all_forecasts()
        
        # Verify model files are saved
        assert os.path.exists(fs_module.MODEL_PATH)
        assert os.path.exists(fs_module.MAPPINGS_PATH)
        
        # Verify database got populated
        forecast_count = test_db.query(Forecast).count()
        assert forecast_count > 0
        
        # Verify metadata fields are populated
        sample_forecast = test_db.query(Forecast).first()
        assert sample_forecast.model_name == "LightGBM"
        assert sample_forecast.model_version == "4.7.0"
        assert sample_forecast.generated_at is not None
        
    finally:
        fs_module.SessionLocal = old_session_local

def test_forecast_horizons_and_multi_sku(test_db):
    # Retrieve forecast summaries for both test SKUs
    summary_1 = ForecastService.get_forecast_summary(test_db, "TEST-0001")
    summary_2 = ForecastService.get_forecast_summary(test_db, "TEST-0002")
    
    # Assert 7, 30, and 90 day horizons exist
    for summary in [summary_1, summary_2]:
        assert "7d" in summary
        assert "30d" in summary
        assert "90d" in summary
        assert "event_adjusted_7d" in summary
        assert "event_adjusted_30d" in summary
        assert "event_adjusted_90d" in summary
        
        # Quantities should be positive and logical
        assert summary["90d"] >= summary["30d"]
        assert summary["30d"] >= summary["7d"]

def test_event_adjusted_multiplier_in_database(test_db):
    # Fetch forecast during the event window (days 15 to 20)
    today = datetime.utcnow().date()
    event_start = today + timedelta(days=15)
    
    forecast_during_event = test_db.query(Forecast).filter(
        Forecast.sku_id == "TEST-0001",
        Forecast.forecast_date == event_start
    ).first()
    
    if forecast_during_event:
        # Event multiplier is 2.5
        # event_adjusted_predicted_demand should equal predicted_demand * 2.5
        expected_adj = forecast_during_event.predicted_demand * 2.5
        assert forecast_during_event.event_adjusted_predicted_demand == pytest.approx(expected_adj, abs=0.05)

def test_downstream_integration(test_db):
    # Run Inventory Health Calculation on the test data (mocking session local in modules)
    import backend.app.ml.inventory_health_service as ih_module
    import backend.app.ml.reorder_service as ro_module
    import backend.app.ml.decision_engine as de_module
    
    old_ih_session = ih_module.SessionLocal
    old_ro_session = ro_module.SessionLocal
    old_de_session = de_module.SessionLocal
    
    ih_module.SessionLocal = lambda: test_db
    ro_module.SessionLocal = lambda: test_db
    de_module.SessionLocal = lambda: test_db
    
    try:
        InventoryHealthService.run_inventory_health_pipeline()
        health_count = test_db.query(SKUHealth).count()
        assert health_count > 0
        
        # Run Reorders calculation
        ReorderService.run_reorder_pipeline()
        
        # Run Centralized Decision Engine
        DecisionEngine.run_decision_pipeline()
    finally:
        ih_module.SessionLocal = old_ih_session
        ro_module.SessionLocal = old_ro_session
        de_module.SessionLocal = old_de_session

    # Check that decision decisions exist in database
    decisions = test_db.query(SKUDecision).all()
    assert len(decisions) > 0
    for d in decisions:
        assert d.sku_id in ["TEST-0001", "TEST-0002"]
        assert d.recommended_action is not None
        assert d.priority in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
