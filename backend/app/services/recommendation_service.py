from sqlalchemy.orm import Session
from backend.app.models.models import Product, SKUHealth, SKUDecision
from backend.app.ml.decision_engine import DecisionEngine

class RecommendationService:
    @staticmethod
    def get_recommendation_for_sku(db: Session, sku_id: str) -> dict:
        """
        Retrieves the unified decision from the Centralized Decision Engine for the SKU.
        If a decision doesn't exist, evaluates it on-the-fly.
        """
        decision = db.query(SKUDecision).filter(SKUDecision.sku_id == sku_id).first()
        
        if not decision:
            # Fallback evaluation on the fly
            product = db.query(Product).filter(Product.sku_id == sku_id).first()
            if product:
                decision = DecisionEngine.evaluate_sku_decision(db, product)
                db.commit()
            else:
                return {
                    "sku_id": sku_id,
                    "status": "HEALTHY",
                    "action": "Maintain operations",
                    "details": "SKU not found. Maintain operations.",
                    "metrics": {}
                }
                
        return {
            "sku_id": decision.sku_id,
            "status": decision.overall_status,
            "action": decision.recommended_action,
            "details": decision.reasoning,
            "metrics": {
                "priority": decision.priority,
                "confidence_score": decision.confidence_score,
                "recommended_quantity": decision.recommended_quantity or 0,
                "recommended_discount": decision.recommended_discount or 0.0,
                "expected_profit": decision.expected_profit or 0.0,
                "expected_revenue": decision.expected_revenue or 0.0,
                "expected_inventory_after_action": decision.expected_inventory_after_action or 0,
                "requires_manager_review": decision.requires_manager_review
            }
        }

    @staticmethod
    def get_all_recommendations(db: Session) -> list:
        """
        Retrieves consolidated recommendations for all non-healthy SKUs from the Decision Engine database.
        """
        # Get all decisions that are not "HEALTHY"
        anomalous_decisions = db.query(SKUDecision).filter(SKUDecision.overall_status != "HEALTHY").all()
        results = []
        for dec in anomalous_decisions:
            product = db.query(Product).filter(Product.sku_id == dec.sku_id).first()
            if not product:
                continue
            rec = RecommendationService.get_recommendation_for_sku(db, dec.sku_id)
            rec["sku_name"] = product.sku_name
            rec["category"] = product.category
            rec["current_stock"] = product.inventory.current_stock if product.inventory else 0
            results.append(rec)
        return results
