from sqlalchemy.orm import Session
from backend.app.database.connection import SessionLocal
from backend.app.models.models import Product, Sale, Inventory, DeadStock, SKUHealth
from datetime import datetime, timedelta

class DeadStockService:
    @staticmethod
    def identify_dead_stock(db: Session) -> int:
        """
        Scans all SKUs, identifies dead stock, stores results in dead_stock table,
        and overrides the status to DEAD STOCK in the sku_health table.
        """
        # Clear previous dead stock records
        db.query(DeadStock).delete()
        
        today = datetime.utcnow().date()
        sixty_days_ago = today - timedelta(days=60)
        
        products = db.query(Product).all()
        count = 0
        
        for product in products:
            inventory = product.inventory
            if not inventory or inventory.current_stock <= 0:
                continue
                
            # Find the most recent sale
            latest_sale = db.query(Sale).filter(
                Sale.sku_id == product.sku_id
            ).order_by(Sale.sale_date.desc()).first()
            
            days_since_last_sale = 999  # default large number if never sold
            if latest_sale:
                days_since_last_sale = (today - latest_sale.sale_date).days
                
            if days_since_last_sale >= 60:
                inventory_value = round(inventory.current_stock * product.cost_price, 2)
                
                # Write to dead_stock table
                dead_rec = DeadStock(
                    sku_id=product.sku_id,
                    days_since_last_sale=days_since_last_sale,
                    inventory_value=inventory_value
                )
                db.add(dead_rec)
                
                # Override health status
                health = db.query(SKUHealth).filter(SKUHealth.sku_id == product.sku_id).first()
                if health:
                    health.status = "DEAD STOCK"
                count += 1
                
        db.commit()
        return count

    @staticmethod
    def run_dead_stock_pipeline():
        """
        Runs dead stock analysis.
        """
        db = SessionLocal()
        try:
            print("Starting dead stock identification pipeline...")
            count = DeadStockService.identify_dead_stock(db)
            print(f"Dead stock pipeline completed! Identified {count} dead stock SKUs.")
        except Exception as e:
            db.rollback()
            print(f"Error running dead stock pipeline: {e}")
            raise e
        finally:
            db.close()
