from sqlalchemy.orm import Session
from backend.app.database.connection import SessionLocal
from backend.app.models.models import Product, Inventory, ReorderRecommendation, SKUHealth, Sale
from backend.app.ml.forecast_service import ForecastService
from backend.app.ml.stockout_service import StockoutService
from datetime import datetime, timedelta
import numpy as np

class ReorderService:
    @staticmethod
    def generate_sku_reorder(db: Session, product: Product) -> ReorderRecommendation:
        """
        Calculates and records reorder recommendations for understocked/risky SKUs.
        """
        sku_id = product.sku_id
        inventory = product.inventory
        if not inventory:
            return None
            
        current_stock = inventory.current_stock
        
        # Fetch lead time
        lead_time = StockoutService.get_lead_time(product.category)
        
        # Get 30d forecast
        forecast_metrics = ForecastService.get_forecast_summary(db, sku_id)
        forecast_demand = forecast_metrics["30d"]
        
        # Get daily sales velocity (last 30 sales)
        last_30_sales = db.query(Sale).filter(
            Sale.sku_id == sku_id
        ).order_by(Sale.sale_date.desc()).limit(30).all()
        sales_velocity = np.mean([s.units_sold for s in last_30_sales]) if last_30_sales else 1.0
        if sales_velocity <= 0:
            sales_velocity = 1.0
            
        # Calculate Safety Stock (e.g. 5 days of demand buffer)
        safety_stock = int(np.ceil(sales_velocity * 5))
        
        # Reorder quantity formula
        reorder_qty = int(np.ceil(forecast_demand - current_stock + safety_stock))
        
        if reorder_qty <= 0:
            return None # No reorder needed
            
        # Calculate expected stockout date
        today = datetime.utcnow().date()
        if current_stock > 0:
            days_to_stockout = current_stock / sales_velocity
            expected_stockout_date = today + timedelta(days=max(1, int(days_to_stockout)))
        else:
            expected_stockout_date = today # already out of stock
            
        # Create or update recommendation
        rec = db.query(ReorderRecommendation).filter(ReorderRecommendation.sku_id == sku_id).first()
        if not rec:
            rec = ReorderRecommendation(sku_id=sku_id)
            db.add(rec)
            
        rec.recommended_quantity = reorder_qty
        rec.expected_stockout_date = expected_stockout_date
        
        return rec

    @staticmethod
    def run_reorder_pipeline():
        """
        Runs the reorder quantity engine for all UNDERSTOCK and STOCKOUT RISK SKUs.
        """
        db = SessionLocal()
        try:
            print("Starting reorder recommendation pipeline...")
            # Clear old reorders
            db.query(ReorderRecommendation).delete()
            
            # Reorder if health status is UNDERSTOCK or STOCKOUT RISK
            risk_healths = db.query(SKUHealth).filter(
                SKUHealth.status.in_(["UNDERSTOCK", "STOCKOUT RISK"])
            ).all()
            
            for health in risk_healths:
                product = db.query(Product).filter(Product.sku_id == health.sku_id).first()
                if product:
                    ReorderService.generate_sku_reorder(db, product)
                    
            db.commit()
            print("Reorder recommendation pipeline completed successfully!")
        except Exception as e:
            db.rollback()
            print(f"Error running reorders pipeline: {e}")
            raise e
        finally:
            db.close()
