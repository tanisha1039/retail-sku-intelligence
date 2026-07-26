from sqlalchemy.orm import Session
from backend.app.database.connection import SessionLocal
from backend.app.models.models import Product, Inventory, SKUHealth, Forecast
from backend.app.ml.forecast_service import ForecastService
from datetime import datetime

class InventoryHealthService:
    @staticmethod
    def calculate_sku_health(db: Session, sku_id: str) -> SKUHealth:
        """
        Calculates inventory ratio and health classification for a single SKU.
        """
        product = db.query(Product).filter(Product.sku_id == sku_id).first()
        if not product or not product.inventory:
            return None
            
        current_stock = product.inventory.current_stock
        
        # Get 30d forecast demand
        forecast_metrics = ForecastService.get_forecast_summary(db, sku_id)
        forecast_30d = forecast_metrics["30d"]
        
        # Avoid division by zero
        if forecast_30d <= 0:
            forecast_30d = 1.0
            
        inventory_ratio = current_stock / forecast_30d
        
        # Health status rules
        excess_units = 0
        shortage_units = 0
        
        if inventory_ratio > 1.5:
            status = "OVERSTOCK"
            # Target healthy inventory is 1.2 * forecast_30d
            excess_units = max(0, int(current_stock - (1.2 * forecast_30d)))
        elif inventory_ratio < 0.7:
            status = "UNDERSTOCK"
            # Target healthy inventory is 1.0 * forecast_30d
            shortage_units = max(0, int((1.0 * forecast_30d) - current_stock))
        else:
            status = "HEALTHY"
            
        # Update or create SKUHealth
        health = db.query(SKUHealth).filter(SKUHealth.sku_id == sku_id).first()
        if not health:
            health = SKUHealth(sku_id=sku_id)
            db.add(health)
            
        health.status = status
        health.inventory_ratio = round(float(inventory_ratio), 4)
        health.excess_units = excess_units
        health.shortage_units = shortage_units
        
        return health

    @staticmethod
    def run_inventory_health_pipeline():
        """
        Runs calculations for all products and updates the database.
        """
        db = SessionLocal()
        try:
            print("Starting inventory health calculation pipeline...")
            products = db.query(Product).all()
            
            for product in products:
                InventoryHealthService.calculate_sku_health(db, product.sku_id)
                
            db.commit()
            print("Inventory health pipeline completed successfully!")
        except Exception as e:
            db.rollback()
            print(f"Error running inventory health pipeline: {e}")
            raise e
        finally:
            db.close()
