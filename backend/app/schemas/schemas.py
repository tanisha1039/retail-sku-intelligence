from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, date

class ProductBase(BaseModel):
    sku_id: str
    sku_name: str
    category: str
    brand: str
    cost_price: float
    selling_price: float

    class Config:
        orm_mode = True

class InventoryBase(BaseModel):
    current_stock: int
    warehouse_stock: int
    last_updated: datetime

    class Config:
        orm_mode = True

class SKUHealthBase(BaseModel):
    status: str
    inventory_ratio: float
    excess_units: int
    shortage_units: int

    class Config:
        orm_mode = True

class RiskPredictionBase(BaseModel):
    risk_level: str
    stockout_probability: float

    class Config:
        orm_mode = True

class ReorderRecommendationBase(BaseModel):
    recommended_quantity: int
    expected_stockout_date: Optional[date] = None

    class Config:
        orm_mode = True

class MarkdownRecommendationBase(BaseModel):
    recommended_discount: float
    expected_units_sold: int
    expected_revenue: float
    expected_profit: float

    class Config:
        orm_mode = True

class DeadStockBase(BaseModel):
    days_since_last_sale: int
    inventory_value: float

    class Config:
        orm_mode = True

# Dashboard Response Schemas
class DashboardSummaryResponse(BaseModel):
    healthy_skus: int
    overstock_skus: int
    understock_skus: int
    dead_stock_skus: int
    stockout_risk_skus: int
    total_recommendations: int

class KPIMetricResponse(BaseModel):
    metric_name: str
    metric_value: float
    last_updated: datetime

    class Config:
        orm_mode = True

# SKU Intelligence Detail
class SKUDetailResponse(BaseModel):
    sku_id: str
    sku_name: str
    category: str
    brand: str
    cost_price: float
    selling_price: float
    current_stock: int
    warehouse_stock: int
    forecast_demand_7d: float
    forecast_demand_30d: float
    forecast_demand_90d: float
    health_status: str
    stockout_risk_level: str
    stockout_probability: float
    recommended_action: str
    recommendation_details: str
    recommendation_metrics: Dict[str, Any]

# AI Copilot Schemas
class CopilotRequest(BaseModel):
    question: str

class CopilotResponse(BaseModel):
    question: str
    sql_query: str
    explanation: str
    columns: List[str]
    data: List[Dict[str, Any]]
