import os
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List, Dict, Any

from backend.app.database.connection import get_db, Base, engine
from backend.app.models.models import (
    Product, Inventory, Sale, Promotion, Forecast,
    SKUHealth, MarkdownRecommendation, ReorderRecommendation,
    DeadStock, RiskPrediction, KPIMetric, EventCalendar, SKUDecision
)
from backend.app.ml.pipeline_manager import PipelineManager
from backend.app.schemas.schemas import (
    DashboardSummaryResponse, KPIMetricResponse, SKUDetailResponse,
    CopilotRequest, CopilotResponse
)
from backend.app.ml.forecast_service import ForecastService
from backend.app.ml.inventory_health_service import InventoryHealthService
from backend.app.ml.dead_stock_service import DeadStockService
from backend.app.ml.stockout_service import StockoutService
from backend.app.ml.markdown_service import MarkdownService
from backend.app.ml.reorder_service import ReorderService
from backend.app.ml.kpi_service import KPIService
from backend.app.services.recommendation_service import RecommendationService
from backend.app.services.copilot_service import CopilotService

app = FastAPI(title="Retail SKU Intelligence Platform API", version="1.0.0")

# Enable CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create database tables automatically if not already present
@app.on_event("startup")
def startup_db_creation():
    Base.metadata.create_all(bind=engine)

@app.get("/")
def read_root():
    return {"message": "Retail SKU Intelligence Platform API is active"}

# ----------------- DASHBOARD ENDPOINTS -----------------

@app.get("/dashboard/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(db: Session = Depends(get_db)):
    """
    Returns aggregate inventory count by health status.
    """
    healthy = db.query(SKUHealth).filter(SKUHealth.status == "HEALTHY").count()
    overstock = db.query(SKUHealth).filter(SKUHealth.status == "OVERSTOCK").count()
    understock = db.query(SKUHealth).filter(SKUHealth.status == "UNDERSTOCK").count()
    dead_stock = db.query(SKUHealth).filter(SKUHealth.status == "DEAD STOCK").count()
    stockout_risk = db.query(SKUHealth).filter(SKUHealth.status == "STOCKOUT RISK").count()
    
    total_recommendations = overstock + understock + dead_stock + stockout_risk
    
    # If database is completely unpopulated, provide placeholder aggregates
    total_skus = db.query(Product).count()
    if total_skus == 0:
        return DashboardSummaryResponse(
            healthy_skus=0,
            overstock_skus=0,
            understock_skus=0,
            dead_stock_skus=0,
            stockout_risk_skus=0,
            total_recommendations=0
        )
        
    return DashboardSummaryResponse(
        healthy_skus=healthy,
        overstock_skus=overstock,
        understock_skus=understock,
        dead_stock_skus=dead_stock,
        stockout_risk_skus=stockout_risk,
        total_recommendations=total_recommendations
    )

@app.get("/dashboard/kpis", response_model=List[KPIMetricResponse])
def get_dashboard_kpis(db: Session = Depends(get_db)):
    """
    Retrieves latest system KPIs.
    """
    kpis = db.query(KPIMetric).all()
    if not kpis:
        # Fallback values if pipeline hasn't run
        import datetime
        fallback_names = [
            "Inventory Turnover", "Days Of Inventory", "Sell Through Rate",
            "Gross Margin", "Markdown ROI", "Revenue Recovery",
            "Stockout Percentage", "Forecast Accuracy", "Inventory Utilization"
        ]
        fallback_vals = [4.2, 87.0, 68.5, 41.2, 145.0, 12500.0, 3.2, 86.8, 54.0]
        return [
            KPIMetricResponse(metric_name=n, metric_value=v, last_updated=datetime.datetime.utcnow())
            for n, v in zip(fallback_names, fallback_vals)
        ]
    return kpis

# ----------------- SKU INTELLIGENCE ENDPOINTS -----------------

@app.get("/sku/{sku_id}", response_model=SKUDetailResponse)
def get_sku_detail(sku_id: str, db: Session = Depends(get_db)):
    """
    Fetches full detail, forecast demands, and optimization actions for a single SKU.
    """
    product = db.query(Product).filter(Product.sku_id == sku_id).first()
    if not product:
        raise HTTPException(status_code=404, detail=f"SKU {sku_id} not found")
        
    inventory = product.inventory
    current_stock = inventory.current_stock if inventory else 0
    warehouse_stock = inventory.warehouse_stock if inventory else 0
    
    # Forecasts
    forecast_metrics = ForecastService.get_forecast_summary(db, sku_id)
    
    # Health status
    health = db.query(SKUHealth).filter(SKUHealth.sku_id == sku_id).first()
    health_status = health.status if health else "HEALTHY"
    
    # Risk
    risk = db.query(RiskPrediction).filter(RiskPrediction.sku_id == sku_id).first()
    risk_level = risk.risk_level if risk else "LOW"
    risk_prob = risk.stockout_probability if risk else 0.0
    
    # Recommendation details
    rec = RecommendationService.get_recommendation_for_sku(db, sku_id)
    
    return SKUDetailResponse(
        sku_id=product.sku_id,
        sku_name=product.sku_name,
        category=product.category,
        brand=product.brand,
        cost_price=product.cost_price,
        selling_price=product.selling_price,
        current_stock=current_stock,
        warehouse_stock=warehouse_stock,
        forecast_demand_7d=forecast_metrics["7d"],
        forecast_demand_30d=forecast_metrics["30d"],
        forecast_demand_90d=forecast_metrics["90d"],
        health_status=health_status,
        stockout_risk_level=risk_level,
        stockout_probability=risk_prob,
        recommended_action=rec["action"],
        recommendation_details=rec["details"],
        recommendation_metrics=rec["metrics"]
    )

@app.get("/skus", response_model=List[Dict[str, Any]])
def list_skus(query: str = "", category: str = "", db: Session = Depends(get_db)):
    """
    Lists product items with basic inventory details, supporting search query and filter.
    """
    q = db.query(Product)
    if query:
        q = q.filter(Product.sku_name.ilike(f"%{query}%") | Product.sku_id.ilike(f"%{query}%"))
    if category:
        q = q.filter(Product.category == category)
        
    products = q.limit(100).all()
    results = []
    for p in products:
        health = db.query(SKUHealth).filter(SKUHealth.sku_id == p.sku_id).first()
        status = health.status if health else "HEALTHY"
        results.append({
            "sku_id": p.sku_id,
            "sku_name": p.sku_name,
            "category": p.category,
            "brand": p.brand,
            "selling_price": p.selling_price,
            "current_stock": p.inventory.current_stock if p.inventory else 0,
            "status": status
        })
    return results

# ----------------- RECOMENDATIONS ENDPOINTS -----------------

@app.get("/recommendations/markdowns")
def get_markdown_recommendations(db: Session = Depends(get_db)):
    """
    Returns active markdown discount suggestions for overstock liquidation.
    """
    recs = db.query(MarkdownRecommendation).all()
    results = []
    for r in recs:
        product = db.query(Product).filter(Product.sku_id == r.sku_id).first()
        if not product:
            continue
        results.append({
            "sku_id": r.sku_id,
            "sku_name": product.sku_name,
            "category": product.category,
            "current_stock": product.inventory.current_stock if product.inventory else 0,
            "original_price": product.selling_price,
            "discount_percentage": r.recommended_discount,
            "discounted_price": round(product.selling_price * (1 - r.recommended_discount), 2),
            "expected_units_sold": r.expected_units_sold,
            "expected_revenue": r.expected_revenue,
            "expected_profit": r.expected_profit
        })
    return results

@app.get("/recommendations/reorders")
def get_reorder_recommendations(db: Session = Depends(get_db)):
    """
    Returns reorder suggestions for understock and stockout-risk SKUs.
    """
    recs = db.query(ReorderRecommendation).all()
    results = []
    for r in recs:
        product = db.query(Product).filter(Product.sku_id == r.sku_id).first()
        if not product:
            continue
        risk = db.query(RiskPrediction).filter(RiskPrediction.sku_id == r.sku_id).first()
        risk_lvl = risk.risk_level if risk else "MEDIUM"
        prob = risk.stockout_probability if risk else 0.5
        
        results.append({
            "sku_id": r.sku_id,
            "sku_name": product.sku_name,
            "category": product.category,
            "current_stock": product.inventory.current_stock if product.inventory else 0,
            "recommended_quantity": r.recommended_quantity,
            "expected_stockout_date": r.expected_stockout_date,
            "risk_level": risk_lvl,
            "stockout_probability": prob
        })
    return results

@app.get("/recommendations/dead-stock")
def get_dead_stock(db: Session = Depends(get_db)):
    """
    Returns dead stock list (no sales for >= 60 days).
    """
    recs = db.query(DeadStock).all()
    results = []
    for r in recs:
        product = db.query(Product).filter(Product.sku_id == r.sku_id).first()
        if not product:
            continue
        results.append({
            "sku_id": r.sku_id,
            "sku_name": product.sku_name,
            "category": product.category,
            "current_stock": product.inventory.current_stock if product.inventory else 0,
            "days_since_last_sale": r.days_since_last_sale,
            "inventory_value": r.inventory_value
        })
    return results

# ----------------- COPILOT CHAT ENDPOINT -----------------

@app.post("/copilot/chat", response_model=CopilotResponse)
def copilot_chat(request: CopilotRequest, db: Session = Depends(get_db)):
    """
    Chat window backend that handles SQL generation, execution, and summarization.
    """
    if not request.question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    res = CopilotService.ask_copilot(db, request.question)
    return res

# ----------------- ML TRIGGER PIPELINE ENDPOINT -----------------

def execute_pipeline():
    """
    Helper function to run all pipelines in strict dependency order.
    """
    PipelineManager.run_full_pipeline()

@app.post("/ml/trigger")
def trigger_ml_pipelines(background_tasks: BackgroundTasks):
    """
    Triggers the continuous ML learning and analysis pipeline in the background.
    """
    background_tasks.add_task(execute_pipeline)
    return {"status": "success", "message": "ML intelligence pipeline execution initiated in the background."}

@app.get("/dashboard/decisions")
def get_dashboard_decisions(db: Session = Depends(get_db)):
    """
    Returns all centralized decisions from the sku_decisions table.
    """
    decisions = db.query(SKUDecision).all()
    results = []
    for d in decisions:
        product = db.query(Product).filter(Product.sku_id == d.sku_id).first()
        if not product:
            continue
        results.append({
            "sku_id": d.sku_id,
            "sku_name": product.sku_name,
            "category": product.category,
            "overall_status": d.overall_status,
            "priority": d.priority,
            "recommended_action": d.recommended_action,
            "recommended_quantity": d.recommended_quantity,
            "recommended_discount": d.recommended_discount,
            "reasoning": d.reasoning,
            "confidence_score": d.confidence_score,
            "expected_profit": d.expected_profit,
            "expected_revenue": d.expected_revenue,
            "expected_inventory_after_action": d.expected_inventory_after_action,
            "requires_manager_review": d.requires_manager_review
        })
    return results

@app.get("/sku/{sku_id}/decision-trace")
def get_sku_decision_trace(sku_id: str, db: Session = Depends(get_db)):
    """
    Returns full inputs trace details that led to a specific decision for debugging and audit trail.
    """
    product = db.query(Product).filter(Product.sku_id == sku_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="SKU not found")
        
    decision = db.query(SKUDecision).filter(SKUDecision.sku_id == sku_id).first()
    if not decision:
        # Evaluate on the fly
        from backend.app.ml.decision_engine import DecisionEngine
        decision = DecisionEngine.evaluate_sku_decision(db, product)
        db.commit()
        
    # Gather inputs
    health = db.query(SKUHealth).filter(SKUHealth.sku_id == sku_id).first()
    risk = db.query(RiskPrediction).filter(RiskPrediction.sku_id == sku_id).first()
    dead = db.query(DeadStock).filter(DeadStock.sku_id == sku_id).first()
    markdown = db.query(MarkdownRecommendation).filter(MarkdownRecommendation.sku_id == sku_id).first()
    reorder = db.query(ReorderRecommendation).filter(ReorderRecommendation.sku_id == sku_id).first()
    
    forecast_sums = ForecastService.get_forecast_summary(db, sku_id)
    
    from backend.app.services.event_service import EventService
    from datetime import datetime
    today = datetime.utcnow().date()
    from backend.app.ml.decision_engine import DecisionEngine
    upcoming_events = EventService.get_upcoming_events(db, product.category, today, lookahead_days=DecisionEngine.EVENT_LOOKAHEAD_DAYS)
    
    trace_events = []
    for e in upcoming_events:
        trace_events.append({
            "event_name": e.event_name,
            "start_date": e.start_date.strftime("%Y-%m-%d"),
            "end_date": e.end_date.strftime("%Y-%m-%d"),
            "multiplier": e.expected_demand_multiplier
        })
        
    return {
        "sku_id": sku_id,
        "sku_name": product.sku_name,
        "inputs": {
            "current_stock": product.inventory.current_stock if product.inventory else 0,
            "normal_forecast_30d": forecast_sums["30d"],
            "event_adjusted_forecast_30d": forecast_sums["event_adjusted_30d"],
            "health_status": health.status if health else "HEALTHY",
            "inventory_ratio": health.inventory_ratio if health else 1.0,
            "stockout_probability": risk.stockout_probability if risk else 0.0,
            "stockout_risk_level": risk.risk_level if risk else "LOW",
            "days_since_last_sale": dead.days_since_last_sale if dead else None,
            "dead_stock_value": dead.inventory_value if dead else None,
            "candidate_markdown_discount": markdown.recommended_discount if markdown else None,
            "candidate_reorder_quantity": reorder.recommended_quantity if reorder else None,
            "upcoming_events_in_window": trace_events
        },
        "decision": {
            "overall_status": decision.overall_status,
            "priority": decision.priority,
            "recommended_action": decision.recommended_action,
            "recommended_quantity": decision.recommended_quantity,
            "recommended_discount": decision.recommended_discount,
            "reasoning": decision.reasoning,
            "confidence_score": decision.confidence_score,
            "expected_inventory_after_action": decision.expected_inventory_after_action,
            "requires_manager_review": decision.requires_manager_review
        }
    }
