import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database.connection import Base
from backend.app.models.models import (
    Product, Inventory, Sale, Promotion, Forecast,
    SKUHealth, MarkdownRecommendation, ReorderRecommendation,
    DeadStock, RiskPrediction, EventCalendar, SKUDecision
)
from backend.app.services.event_service import EventService
from backend.app.ml.forecast_service import ForecastService
from backend.app.ml.decision_engine import DecisionEngine
from backend.app.ml.pipeline_manager import PipelineManager

# Setup clean test SQLite database
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_sku_db.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture(scope="function")
def db_session():
    # Create tables
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        # Drop tables
        Base.metadata.drop_all(bind=engine)

def test_event_multipliers(db_session):
    today = datetime.utcnow().date()
    
    # Seed events
    evt1 = EventCalendar(
        event_name="Test Black Friday",
        event_type="PROMOTION",
        category="Electronics",
        start_date=today + timedelta(days=2),
        end_date=today + timedelta(days=5),
        expected_demand_multiplier=3.0,
        priority=3
    )
    evt2 = EventCalendar(
        event_name="Test Global Christmas",
        event_type="HOLIDAY",
        category=None,
        start_date=today + timedelta(days=10),
        end_date=today + timedelta(days=15),
        expected_demand_multiplier=2.0,
        priority=1
    )
    db_session.add_all([evt1, evt2])
    db_session.commit()
    
    # Test multipliers
    mult_elec = EventService.get_active_event_multiplier(db_session, "Electronics", today + timedelta(days=3))
    assert mult_elec == 3.0
    
    mult_grocery = EventService.get_active_event_multiplier(db_session, "Grocery", today + timedelta(days=3))
    assert mult_grocery == 1.0  # Electronics event is not category-global
    
    mult_global = EventService.get_active_event_multiplier(db_session, "Grocery", today + timedelta(days=12))
    assert mult_global == 2.0  # Christmas is global

def test_hold_for_event_decision(db_session):
    today = datetime.utcnow().date()
    
    # Seed product & inventory
    p = Product(
        sku_id="SKU-TEST01",
        sku_name="Test TV",
        category="Electronics",
        brand="BrandX",
        cost_price=100.0,
        selling_price=200.0
    )
    inv = Inventory(
        sku_id="SKU-TEST01",
        current_stock=300,
        warehouse_stock=500
    )
    health = SKUHealth(
        sku_id="SKU-TEST01",
        status="OVERSTOCK",
        inventory_ratio=3.75,
        excess_units=200
    )
    db_session.add_all([p, inv, health])
    db_session.commit()
    
    # Seed forecasts (90 days total, normal predicted demand = 2.67 units/day, event multiplier = 3.0 on days 4-8)
    evt = EventCalendar(
        event_name="Mega Electronic Promo",
        event_type="PROMOTION",
        category="Electronics",
        start_date=today + timedelta(days=4),
        end_date=today + timedelta(days=8),
        expected_demand_multiplier=3.0,
        priority=3
    )
    db_session.add(evt)
    db_session.commit()
    
    # Bulk save forecasts
    forecasts = []
    for i in range(90):
        f_date = today + timedelta(days=i)
        normal_demand = 2.67
        mult = 3.0 if 4 <= i <= 8 else 1.0
        forecasts.append(Forecast(
            sku_id="SKU-TEST01",
            forecast_date=f_date,
            predicted_demand=normal_demand,
            event_adjusted_predicted_demand=normal_demand * mult
        ))
    db_session.add_all(forecasts)
    db_session.commit()
    
    # We expect event adjusted demand in next 30 days to be:
    # 5 days of boosted demand (2.67 * 3 = 8.01) + 25 days of normal demand (2.67)
    # Total = 40.05 + 66.75 = 106.8
    # Since 106.8 < 300 * 0.85 (255), this will NOT naturally clear the stock.
    # Let's test the holding trigger. What if we seed the event multiplier to be very high (e.g. 10.0)?
    evt.expected_demand_multiplier = 10.0
    db_session.commit()
    
    # Re-evaluate forecasts with new multiplier
    for f in forecasts:
        i = (f.forecast_date - today).days
        mult = 10.0 if 4 <= i <= 8 else 1.0
        f.event_adjusted_predicted_demand = f.predicted_demand * mult
    db_session.commit()
    
    # Expected event adjusted demand in next 30 days = 5 * (2.67 * 10) + 25 * 2.67 = 133.5 + 66.75 = 200.25
    # What if the stock is 220?
    inv.current_stock = 220
    db_session.commit()
    
    # Now 200.25 >= 220 * 0.85 (187), so it should hold!
    decision = DecisionEngine.evaluate_sku_decision(db_session, p)
    assert decision.recommended_action == "HOLD_FOR_EVENT"
    assert decision.recommended_discount == 0.0
    assert "preserve margin" in decision.reasoning.lower()

def test_markdown_override_decision(db_session):
    today = datetime.utcnow().date()
    
    # Seed product & inventory
    p = Product(
        sku_id="SKU-TEST02",
        sku_name="Test Shirt",
        category="Fashion",
        brand="Zara",
        cost_price=10.0,
        selling_price=30.0
    )
    inv = Inventory(
        sku_id="SKU-TEST02",
        current_stock=1000,
        warehouse_stock=500
    )
    health = SKUHealth(
        sku_id="SKU-TEST02",
        status="OVERSTOCK",
        inventory_ratio=10.0,
        excess_units=900
    )
    markdown = MarkdownRecommendation(
        sku_id="SKU-TEST02",
        recommended_discount=0.20,
        expected_units_sold=400,
        expected_revenue=9600.0,
        expected_profit=5600.0
    )
    db_session.add_all([p, inv, health, markdown])
    db_session.commit()
    
    # Seed forecasts: normal predicted demand = 1.0 unit/day. Even with event (multiplier=2.0),
    # adjusted demand will be far below the 1000 units stock.
    forecasts = []
    for i in range(90):
        f_date = today + timedelta(days=i)
        forecasts.append(Forecast(
            sku_id="SKU-TEST02",
            forecast_date=f_date,
            predicted_demand=1.0,
            event_adjusted_predicted_demand=2.0 if i < 10 else 1.0
        ))
    db_session.add_all(forecasts)
    db_session.commit()
    
    # Event-adjusted 30d demand = 10 * 2.0 + 20 * 1.0 = 40 units.
    # 40 < 1000 * 0.85 (850), so markdown optimizer should proceed.
    decision = DecisionEngine.evaluate_sku_decision(db_session, p)
    assert decision.recommended_action == "APPLY_MARKDOWN"
    assert decision.recommended_discount == 0.20
    assert decision.priority == "HIGH"  # overstock value = 1000 * 30 = 30000 > 2000

def test_understock_priority_decision(db_session):
    today = datetime.utcnow().date()
    p = Product(
        sku_id="SKU-TEST03",
        sku_name="Test Milk",
        category="Grocery",
        brand="Dole",
        cost_price=2.0,
        selling_price=4.0
    )
    inv = Inventory(
        sku_id="SKU-TEST03",
        current_stock=5,
        warehouse_stock=10
    )
    health = SKUHealth(
        sku_id="SKU-TEST03",
        status="UNDERSTOCK",
        inventory_ratio=0.1,
        shortage_units=50
    )
    risk = RiskPrediction(
        sku_id="SKU-TEST03",
        risk_level="HIGH",
        stockout_probability=0.92
    )
    reorder = ReorderRecommendation(
        sku_id="SKU-TEST03",
        recommended_quantity=60,
        expected_stockout_date=today + timedelta(days=1)
    )
    db_session.add_all([p, inv, health, risk, reorder])
    db_session.commit()
    
    # Forecasts
    forecasts = [Forecast(sku_id="SKU-TEST03", forecast_date=today + timedelta(days=i), predicted_demand=3.0) for i in range(90)]
    db_session.add_all(forecasts)
    db_session.commit()
    
    decision = DecisionEngine.evaluate_sku_decision(db_session, p)
    assert decision.recommended_action == "URGENT_REORDER"
    assert decision.priority == "CRITICAL"
    assert decision.recommended_quantity == 60
