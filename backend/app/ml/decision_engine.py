import os
from sqlalchemy.orm import Session
from datetime import datetime, date
from backend.app.database.connection import SessionLocal
from backend.app.models.models import (
    Product, SKUHealth, MarkdownRecommendation,
    ReorderRecommendation, DeadStock, RiskPrediction, SKUDecision
)
from backend.app.services.event_service import EventService
from backend.app.ml.forecast_service import ForecastService

class DecisionEngine:
    # Configurable parameters (can also be loaded from env)
    EVENT_LOOKAHEAD_DAYS = int(os.getenv("DECISION_EVENT_LOOKAHEAD_DAYS", "30"))
    EVENT_CLEARANCE_THRESHOLD = float(os.getenv("DECISION_EVENT_CLEARANCE_THRESHOLD", "0.85"))

    @staticmethod
    def evaluate_sku_decision(db: Session, product: Product) -> SKUDecision:
        """
        Gathers model outputs and applies centralized business rules to compute a unified decision.
        """
        sku_id = product.sku_id
        
        # 1. Fetch current operational data
        inventory = product.inventory
        current_stock = inventory.current_stock if inventory else 0
        
        # 2. Fetch specialized model outputs
        health = db.query(SKUHealth).filter(SKUHealth.sku_id == sku_id).first()
        status = health.status if health else "HEALTHY"
        
        risk = db.query(RiskPrediction).filter(RiskPrediction.sku_id == sku_id).first()
        risk_level = risk.risk_level if risk else "LOW"
        stockout_prob = risk.stockout_probability if risk else 0.0
        
        dead = db.query(DeadStock).filter(DeadStock.sku_id == sku_id).first()
        
        markdown = db.query(MarkdownRecommendation).filter(MarkdownRecommendation.sku_id == sku_id).first()
        reorder = db.query(ReorderRecommendation).filter(ReorderRecommendation.sku_id == sku_id).first()
        
        # 3. Retrieve forecast summaries
        forecast_sums = ForecastService.get_forecast_summary(db, sku_id)
        normal_demand_30d = forecast_sums["30d"]
        event_adjusted_demand_30d = forecast_sums["event_adjusted_30d"]
        
        # 4. Fetch upcoming events
        today = datetime.utcnow().date()
        upcoming_events = EventService.get_upcoming_events(
            db, product.category, today, lookahead_days=DecisionEngine.EVENT_LOOKAHEAD_DAYS
        )
        
        # Initialize default decision parameters
        overall_status = status
        recommended_action = "MAINTAIN_OPERATIONS"
        recommended_quantity = 0
        recommended_discount = 0.0
        reasoning = "Inventory levels are healthy. No action required."
        confidence_score = 0.90
        expected_profit = 0.0
        expected_revenue = 0.0
        expected_inventory_after = max(0, current_stock - int(normal_demand_30d))
        requires_review = False
        priority = "LOW"
        
        # Rules logic based on status
        if status == "DEAD STOCK" and dead:
            overall_status = "DEAD STOCK"
            recommended_action = "CLEARANCE_LIQUIDATION"
            recommended_discount = 0.30 # Default 30% clearance liquidation
            expected_revenue = round(current_stock * product.selling_price * 0.70, 2)
            expected_profit = round(expected_revenue - (current_stock * product.cost_price), 2)
            expected_inventory_after = 0
            reasoning = f"Zero sales activity for {dead.days_since_last_sale} days. Recommend clearancing stock through liquidation campaign."
            confidence_score = 0.95
            
        elif status == "OVERSTOCK":
            overall_status = "OVERSTOCK"
            
            # Check if there is an upcoming event within the lookahead window
            active_event = None
            for event in upcoming_events:
                # Pick the event with the highest multiplier
                if not active_event or event.expected_demand_multiplier > active_event.expected_demand_multiplier:
                    active_event = event
            
            if active_event:
                # Calculate expected inventory remaining after event-adjusted demand
                expected_inventory_after = max(0, current_stock - int(event_adjusted_demand_30d))
                
                # Check if the upcoming event is expected to naturally clear the excess stock
                # If event demand consumes at least clearance threshold of current stock
                if event_adjusted_demand_30d >= (current_stock * DecisionEngine.EVENT_CLEARANCE_THRESHOLD):
                    recommended_action = "HOLD_FOR_EVENT"
                    recommended_discount = 0.0
                    reasoning = (
                        f"Upcoming event '{active_event.event_name}' starts on {active_event.start_date}. "
                        f"Event-adjusted 30-day forecast is {event_adjusted_demand_30d} units, which will naturally "
                        f"clear the stock. Recommending HOLD instead of markdown to preserve margin."
                    )
                    confidence_score = 0.90
                    expected_revenue = round(min(current_stock, event_adjusted_demand_30d) * product.selling_price, 2)
                    expected_profit = round(expected_revenue - (min(current_stock, event_adjusted_demand_30d) * product.cost_price), 2)
                else:
                    # Significant excess remains even with the event boost! Apply markdown.
                    if markdown:
                        recommended_action = "APPLY_MARKDOWN"
                        recommended_discount = markdown.recommended_discount
                        expected_profit = markdown.expected_profit
                        expected_revenue = markdown.expected_revenue
                        expected_inventory_after = max(0, current_stock - markdown.expected_units_sold)
                        disc_pct = int(markdown.recommended_discount * 100)
                        reasoning = (
                            f"Upcoming event '{active_event.event_name}' is not expected to clear the stock "
                            f"(projected remaining: {expected_inventory_after} units). "
                            f"Recommending markdown discount of {disc_pct}% to optimize clearance."
                        )
                        confidence_score = 0.85
                    else:
                        recommended_action = "APPLY_MARKDOWN"
                        recommended_discount = 0.15 # Default fallback
                        reasoning = f"Excess inventory persists after upcoming event. Recommending a 15% markdown."
                        confidence_score = 0.75
            else:
                # No upcoming event
                if markdown:
                    recommended_action = "APPLY_MARKDOWN"
                    recommended_discount = markdown.recommended_discount
                    expected_profit = markdown.expected_profit
                    expected_revenue = markdown.expected_revenue
                    expected_inventory_after = max(0, current_stock - markdown.expected_units_sold)
                    disc_pct = int(markdown.recommended_discount * 100)
                    reasoning = f"No relevant upcoming event. Recommend markdown of {disc_pct}% to clear excess stock."
                    confidence_score = 0.88
                else:
                    recommended_action = "APPLY_MARKDOWN"
                    recommended_discount = 0.10
                    reasoning = "Excess stock detected. Recommend product bundling or a 10% promotional discount."
                    confidence_score = 0.70
                    
        elif status in ["UNDERSTOCK", "STOCKOUT RISK"] or risk_level == "HIGH":
            # Decide if urgent or normal reorder
            if risk_level == "HIGH" or status == "STOCKOUT RISK":
                overall_status = "STOCKOUT RISK"
                recommended_action = "URGENT_REORDER"
                recommended_quantity = reorder.recommended_quantity if reorder else 100
                expected_inventory_after = current_stock + recommended_quantity - int(normal_demand_30d)
                prob_pct = int(stockout_prob * 100)
                reasoning = (
                    f"CRITICAL: High stockout risk (Probability: {prob_pct}%). "
                    f"Urgent reorder of {recommended_quantity} units is required immediately."
                )
                confidence_score = 0.95
                requires_review = True
            else:
                overall_status = "UNDERSTOCK"
                recommended_action = "NORMAL_REORDER"
                recommended_quantity = reorder.recommended_quantity if reorder else 50
                expected_inventory_after = current_stock + recommended_quantity - int(normal_demand_30d)
                reasoning = (
                    f"Stock levels are insufficient to meet forecast demand. "
                    f"Recommended reorder of {recommended_quantity} units."
                )
                confidence_score = 0.88
                
        else: # HEALTHY
            # Double check if risk level is High despite being marked healthy (just in case)
            if risk_level == "HIGH":
                overall_status = "STOCKOUT RISK"
                recommended_action = "URGENT_REORDER"
                recommended_quantity = reorder.recommended_quantity if reorder else 100
                expected_inventory_after = current_stock + recommended_quantity - int(normal_demand_30d)
                reasoning = f"Urgent reorder required. Stockout risk classifier returned HIGH risk."
                confidence_score = 0.92
                requires_review = True
            else:
                overall_status = "HEALTHY"
                recommended_action = "MAINTAIN_OPERATIONS"
                reasoning = "Inventory levels are healthy. No action required."
                confidence_score = 0.92

        # 5. Compute Priority Level (CRITICAL, HIGH, MEDIUM, LOW)
        # Priority logic considers: stockout probability, revenue at risk, dead stock capital value.
        if recommended_action == "URGENT_REORDER":
            priority = "CRITICAL"
        elif recommended_action == "CLEARANCE_LIQUIDATION":
            # If dead stock value is very high, mark as HIGH, else MEDIUM
            priority = "HIGH" if (dead.inventory_value if dead else 0) > 1000 else "MEDIUM"
        elif recommended_action == "APPLY_MARKDOWN":
            # Overstock value
            overstock_val = current_stock * product.selling_price
            priority = "HIGH" if overstock_val > 2000 else "MEDIUM"
        elif recommended_action == "HOLD_FOR_EVENT":
            priority = "MEDIUM"
        elif recommended_action == "NORMAL_REORDER":
            priority = "MEDIUM"
        else:
            priority = "LOW"

        # Update or create SKUDecision
        decision = db.query(SKUDecision).filter(SKUDecision.sku_id == sku_id).first()
        if not decision:
            decision = SKUDecision(sku_id=sku_id)
            db.add(decision)
            
        decision.overall_status = overall_status
        decision.priority = priority
        decision.recommended_action = recommended_action
        decision.recommended_quantity = recommended_quantity
        decision.recommended_discount = recommended_discount
        decision.reasoning = reasoning
        decision.confidence_score = round(float(confidence_score), 4)
        decision.expected_profit = round(float(expected_profit), 2)
        decision.expected_revenue = round(float(expected_revenue), 2)
        decision.expected_inventory_after_action = expected_inventory_after
        decision.requires_manager_review = requires_review
        
        return decision

    @staticmethod
    def run_decision_pipeline():
        """
        Runs centralized decision calculations for all products in the database.
        """
        db = SessionLocal()
        try:
            print("Starting Centralized Decision Engine pipeline...")
            products = db.query(Product).all()
            
            # Clear old decisions to prevent stale states
            db.query(SKUDecision).delete()
            db.commit()
            
            for product in products:
                DecisionEngine.evaluate_sku_decision(db, product)
                
            db.commit()
            print("Centralized Decision Engine pipeline completed successfully!")
        except Exception as e:
            db.rollback()
            print(f"Error in Decision Engine pipeline: {e}")
            raise e
        finally:
            db.close()
