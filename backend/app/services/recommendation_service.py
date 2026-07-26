from sqlalchemy.orm import Session
from backend.app.models.models import (
    Product, SKUHealth, MarkdownRecommendation,
    ReorderRecommendation, DeadStock, RiskPrediction
)

class RecommendationService:
    @staticmethod
    def get_recommendation_for_sku(db: Session, sku_id: str) -> dict:
        """
        Aggregates outputs from the health, dead stock, markdown, and reorder engines
        to build a single cohesive action plan for the SKU.
        """
        # Fetch status
        health = db.query(SKUHealth).filter(SKUHealth.sku_id == sku_id).first()
        status = health.status if health else "HEALTHY"
        
        # Default response
        recommendation = {
            "sku_id": sku_id,
            "status": status,
            "action": "Maintain operations",
            "details": "Inventory levels are healthy. No action required.",
            "metrics": {}
        }
        
        if status == "OVERSTOCK":
            # Fetch markdown recommendation
            markdown = db.query(MarkdownRecommendation).filter(MarkdownRecommendation.sku_id == sku_id).first()
            if markdown:
                disc_pct = int(markdown.recommended_discount * 100)
                recommendation.update({
                    "action": f"Apply Markdown of {disc_pct}%",
                    "details": (
                        f"Excess inventory is locking capital. Recommended markdown discount is {disc_pct}%. "
                        f"Expected to sell {markdown.expected_units_sold} units, generating "
                        f"${markdown.expected_revenue:,.2f} in revenue and ${markdown.expected_profit:,.2f} in profit."
                    ),
                    "metrics": {
                        "recommended_discount": markdown.recommended_discount,
                        "expected_units_sold": markdown.expected_units_sold,
                        "expected_revenue": markdown.expected_revenue,
                        "expected_profit": markdown.expected_profit
                    }
                })
            else:
                recommendation.update({
                    "action": "Run Promotional Campaign",
                    "details": "Excess stock detected. Recommend product bundling or a 10% promotional discount."
                })
                
        elif status == "UNDERSTOCK":
            # Fetch reorder recommendation
            reorder = db.query(ReorderRecommendation).filter(ReorderRecommendation.sku_id == sku_id).first()
            if reorder:
                date_str = reorder.expected_stockout_date.strftime("%Y-%m-%d") if reorder.expected_stockout_date else "soon"
                recommendation.update({
                    "action": f"Reorder {reorder.recommended_quantity} Units",
                    "details": (
                        f"Current stock is insufficient to meet forecasted demand. "
                        f"Recommended reorder quantity is {reorder.recommended_quantity} units. "
                        f"Estimated stockout date if no action is taken is {date_str}."
                    ),
                    "metrics": {
                        "recommended_quantity": reorder.recommended_quantity,
                        "expected_stockout_date": date_str
                    }
                })
            else:
                recommendation.update({
                    "action": "Initiate Replenishment",
                    "details": "Stock is running low. Recommend ordering replenishment stock."
                })
                
        elif status == "DEAD STOCK":
            # Fetch dead stock information
            dead = db.query(DeadStock).filter(DeadStock.sku_id == sku_id).first()
            if dead:
                recommendation.update({
                    "action": "Initiate Clearance Campaign",
                    "details": (
                        f"Product has experienced 0 sales for {dead.days_since_last_sale} days. "
                        f"Currently holding ${dead.inventory_value:,.2f} in frozen capital value. "
                        f"Recommend liquidating stock through extreme markdown (30%+) or offloading."
                    ),
                    "metrics": {
                        "days_since_last_sale": dead.days_since_last_sale,
                        "inventory_value": dead.inventory_value
                    }
                })
            else:
                recommendation.update({
                    "action": "Initiate Clearance Campaign",
                    "details": "Zero sales activity in the last 60 days. Liquidate inventory."
                })
                
        elif status == "STOCKOUT RISK":
            # Fetch reorder and risk info
            reorder = db.query(ReorderRecommendation).filter(ReorderRecommendation.sku_id == sku_id).first()
            risk = db.query(RiskPrediction).filter(RiskPrediction.sku_id == sku_id).first()
            
            prob_pct = int(risk.stockout_probability * 100) if risk else 85
            reorder_qty = reorder.recommended_quantity if reorder else 100
            
            recommendation.update({
                "action": "Urgent Replenishment",
                "details": (
                    f"CRITICAL: High stockout risk (Probability: {prob_pct}%). "
                    f"Urgent reorder of {reorder_qty} units required immediately. "
                    f"Lead time delivery window is tight."
                ),
                "metrics": {
                    "stockout_probability": risk.stockout_probability if risk else 0.85,
                    "recommended_quantity": reorder_qty
                }
            })
            
        return recommendation

    @staticmethod
    def get_all_recommendations(db: Session) -> list:
        """
        Retrieves consolidated recommendations for all non-healthy SKUs.
        """
        anomalous_skus = db.query(SKUHealth).filter(SKUHealth.status != "HEALTHY").all()
        results = []
        for health in anomalous_skus:
            product = db.query(Product).filter(Product.sku_id == health.sku_id).first()
            if not product:
                continue
            rec = RecommendationService.get_recommendation_for_sku(db, health.sku_id)
            rec["sku_name"] = product.sku_name
            rec["category"] = product.category
            rec["current_stock"] = product.inventory.current_stock if product.inventory else 0
            results.append(rec)
        return results
