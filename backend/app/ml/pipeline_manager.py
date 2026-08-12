from backend.app.ml.forecast_service import ForecastService
from backend.app.ml.inventory_health_service import InventoryHealthService
from backend.app.ml.dead_stock_service import DeadStockService
from backend.app.ml.stockout_service import StockoutService
from backend.app.ml.markdown_service import MarkdownService
from backend.app.ml.reorder_service import ReorderService
from backend.app.ml.decision_engine import DecisionEngine
from backend.app.ml.kpi_service import KPIService

class PipelineManager:
    @staticmethod
    def run_full_pipeline():
        """
        Orchestrates and executes all platform pipelines in strict dependency order.
        """
        print("=== Initiating Platform Pipeline Orchestration ===")
        
        # 1. Demand Forecasting (Prophet/EMA) - populates normal and event-adjusted forecasts
        ForecastService.run_all_forecasts()
        
        # 2. Inventory Health (Ratio Analysis)
        InventoryHealthService.run_inventory_health_pipeline()
        
        # 3. Dead Stock Detection (Idle Detection)
        DeadStockService.run_dead_stock_pipeline()
        
        # 4. Stockout Risk Classifier (Random Forest)
        StockoutService.run_stockout_pipeline()
        
        # 5. Markdown Optimizer (XGBoost simulation of optimal markdown candidates)
        MarkdownService.optimize_markdowns()
        
        # 6. Reorder Engine (replenishment quantity calculations)
        ReorderService.run_reorder_pipeline()
        
        # 7. Centralized Decision Engine (resolves hold actions, urgent orders, liquidation, priorities)
        DecisionEngine.run_decision_pipeline()
        
        # 8. KPI Aggregation (platform performance indicators calculations)
        KPIService.run_kpi_pipeline()
        
        print("=== Platform Pipeline Orchestration Completed Successfully ===")
