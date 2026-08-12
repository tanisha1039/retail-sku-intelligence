import os
import re
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import Dict, Any, Tuple

# Try to import openai
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

# Database DDL description for prompt context
DB_SCHEMA_PROMPT = """
We have a PostgreSQL database with the following tables:
1. products (sku_id String PK, sku_name String, category String, brand String, cost_price Float, selling_price Float)
2. inventory (inventory_id Integer PK, sku_id String FK, current_stock Integer, warehouse_stock Integer, last_updated DateTime)
3. sales (sale_id Integer PK, sku_id String FK, sale_date Date, units_sold Integer, revenue Float, selling_price Float)
4. promotions (promotion_id Integer PK, sku_id String FK, discount_percentage Float, start_date Date, end_date Date)
5. forecasts (forecast_id Integer PK, sku_id String FK, forecast_date Date, predicted_demand Float, event_adjusted_predicted_demand Float)
6. sku_health (health_id Integer PK, sku_id String FK, status String, inventory_ratio Float, excess_units Integer, shortage_units Integer)
7. markdown_recommendations (id Integer PK, sku_id String FK, recommended_discount Float, expected_units_sold Integer, expected_revenue Float, expected_profit Float)
8. reorder_recommendations (id Integer PK, sku_id String FK, recommended_quantity Integer, expected_stockout_date Date)
9. dead_stock (id Integer PK, sku_id String FK, days_since_last_sale Integer, inventory_value Float)
10. risk_predictions (id Integer PK, sku_id String FK, risk_level String, stockout_probability Float)
11. kpi_metrics (id Integer PK, metric_name String, metric_value Float, last_updated DateTime)
12. event_calendar (event_id Integer PK, event_name String, event_type String, category String, start_date Date, end_date Date, expected_demand_multiplier Float, priority Integer)
13. sku_decisions (decision_id Integer PK, sku_id String FK, overall_status String, priority String, recommended_action String, recommended_quantity Integer, recommended_discount Float, reasoning String, confidence_score Float, expected_profit Float, expected_revenue Float, expected_inventory_after_action Integer, requires_manager_review Boolean, last_updated DateTime)

Important: Write standard SQL queries. Use read-only SELECT statements only. Keep queries simple and join tables via sku_id when necessary.
"""

class CopilotService:
    @staticmethod
    def _execute_sql(db: Session, query: str) -> Tuple[list, list]:
        """
        Executes a SELECT query safely and returns column names and row values.
        """
        # Validate read-only SELECT
        clean_query = query.strip().upper()
        if not clean_query.startswith("SELECT"):
            raise ValueError("Only SELECT queries are allowed for security reasons.")
            
        # Use regex word boundaries to prevent false positives on substrings like 'LAST_UPDATED'
        forbidden_pattern = r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE)\b"
        if re.search(forbidden_pattern, clean_query):
            raise ValueError("Modifying or schema-changing queries are strictly prohibited.")

        result = db.execute(text(query))
        columns = list(result.keys())
        rows = [dict(zip(columns, row)) for row in result.fetchall()]
        return columns, rows

    @staticmethod
    def _fallback_nl_to_sql(question: str) -> Tuple[str, str]:
        """
        Robust offline rule-based query compiler for standard SKU questions.
        """
        q = question.lower()
        
        # 1. "Show all overstocked SKUs"
        if "overstock" in q and ("show" in q or "list" in q or "get" in q or "all" in q):
            sql = (
                "SELECT p.sku_id, p.sku_name, p.category, i.current_stock, h.excess_units "
                "FROM products p "
                "JOIN inventory i ON p.sku_id = i.sku_id "
                "JOIN sku_health h ON p.sku_id = h.sku_id "
                "WHERE h.status = 'OVERSTOCK' "
                "ORDER BY h.excess_units DESC LIMIT 15;"
            )
            explanation = "Here are the top overstocked items based on the latest 30-day demand forecast ratios."
            return sql, explanation
            
        # 2. "Which products require discounts?" / "markdown"
        if "discount" in q or "markdown" in q:
            sql = (
                "SELECT p.sku_id, p.sku_name, p.category, r.recommended_discount * 100 as discount_pct, "
                "r.expected_units_sold, r.expected_profit "
                "FROM products p "
                "JOIN markdown_recommendations r ON p.sku_id = r.sku_id "
                "ORDER BY r.expected_profit DESC LIMIT 15;"
            )
            explanation = "These products have excess stock and would benefit from clearance discounts to maximize profit recovery."
            return sql, explanation
            
        # 3. "Why is Electronics inventory high?" / "category inventory"
        if "electronics" in q and "high" in q or "electronics inventory" in q:
            sql = (
                "SELECT p.sku_id, p.sku_name, i.current_stock, h.status, h.inventory_ratio "
                "FROM products p "
                "JOIN inventory i ON p.sku_id = i.sku_id "
                "JOIN sku_health h ON p.sku_id = h.sku_id "
                "WHERE p.category = 'Electronics' AND h.status = 'OVERSTOCK' "
                "ORDER BY i.current_stock DESC LIMIT 10;"
            )
            explanation = "Electronics inventory is high because demand forecasts for these items have dropped below replenishment rates, causing elevated ratios."
            return sql, explanation

        # 4. "What are the most risky SKUs?" / "stockout risk"
        if "risky" in q or "stockout" in q or "risk" in q:
            sql = (
                "SELECT p.sku_id, p.sku_name, p.category, r.risk_level, r.stockout_probability * 100 as probability_pct "
                "FROM products p "
                "JOIN risk_predictions r ON p.sku_id = r.sku_id "
                "WHERE r.risk_level = 'HIGH' "
                "ORDER BY r.stockout_probability DESC LIMIT 15;"
            )
            explanation = "Here are the products predicted by our Random Forest classifier to be at high risk of depletion prior to lead time replenishment."
            return sql, explanation

        # 5. "Show dead stock inventory" / "dead stock"
        if "dead stock" in q or "deadstock" in q:
            sql = (
                "SELECT p.sku_id, p.sku_name, p.category, d.days_since_last_sale, d.inventory_value "
                "FROM products p "
                "JOIN dead_stock d ON p.sku_id = d.sku_id "
                "ORDER BY d.inventory_value DESC LIMIT 15;"
            )
            explanation = "The following products have generated zero sales for 60+ days but are still occupying warehouse space."
            return sql, explanation

        # 6. "How much revenue is locked in overstock?" / "locked in overstock"
        if "revenue" in q and "overstock" in q or "locked" in q:
            sql = (
                "SELECT SUM(h.excess_units) as total_excess_units, "
                "SUM(h.excess_units * p.cost_price) as locked_carrying_cost, "
                "SUM(h.excess_units * p.selling_price) as locked_sales_value "
                "FROM products p "
                "JOIN sku_health h ON p.sku_id = h.sku_id "
                "WHERE h.status = 'OVERSTOCK';"
            )
            explanation = "This query sums the cost and retail value of all excess stock units classified as overstocked."
            return sql, explanation
            
        # Default fallback query (returns high-level KPIs)
        sql = "SELECT metric_name, metric_value, last_updated FROM kpi_metrics ORDER BY metric_value DESC;"
        explanation = "I executed a default KPI query to provide a snapshot of platform performance, as the question was general."
        return sql, explanation

    @staticmethod
    def ask_copilot(db: Session, question: str) -> Dict[str, Any]:
        """
        Core entry point for the AI Copilot. Translates NL to SQL, executes SQL, and explains result.
        """
        api_key = os.getenv("OPENAI_API_KEY", "")
        
        # If API key is missing or SDK isn't installed, run the offline rule engine
        if not api_key or not OPENAI_AVAILABLE:
            sql, explanation = CopilotService._fallback_nl_to_sql(question)
            try:
                cols, rows = CopilotService._execute_sql(db, sql)
                
                # Enrich the text explanation with aggregate details if relevant
                if "locked" in question.lower() and rows:
                    row = rows[0]
                    cc = row.get('locked_carrying_cost') or 0
                    rv = row.get('locked_sales_value') or 0
                    explanation = (
                        f"Currently, there is a total carrying cost of **${cc:,.2f}** locked in overstock. "
                        f"If cleared, this represents **${rv:,.2f}** in retail sales value."
                    )
                elif "overstock" in question.lower() and rows:
                    explanation = f"I found **{len(rows)}** overstocked SKUs. The top overstocked item is **{rows[0]['sku_name']}** with **{rows[0]['excess_units']}** excess units."
                elif "dead stock" in question.lower() and rows:
                    tot_val = sum([r['inventory_value'] for r in rows])
                    explanation = f"I found **{len(rows)}** products classified as Dead Stock. Total capital locked in dead stock is **${tot_val:,.2f}**."
                elif "risky" in question.lower() and rows:
                    explanation = f"There are **{len(rows)}** high-risk products nearing stockout. The highest risk is **{rows[0]['sku_name']}** with a stockout probability of **{rows[0]['probability_pct']:.1f}%**."
                
                return {
                    "question": question,
                    "sql_query": sql,
                    "explanation": explanation,
                    "columns": cols,
                    "data": rows
                }
            except Exception as e:
                return {
                    "question": question,
                    "sql_query": sql,
                    "explanation": f"I tried to run the query but encountered a database error: {e}",
                    "columns": [],
                    "data": []
                }

        # --- ONLINE LLM TRANSLATOR ---
        try:
            # Use Gemini API via OpenAI Compatibility endpoint
            gemini_key = os.getenv("GEMINI_API_KEY") or api_key
            client = OpenAI(
                api_key=gemini_key,
                base_url="https://generativelanguage.googleapis.com/v1beta/"
            )
            
            # Step 1: NL to SQL
            translation_prompt = (
                f"{DB_SCHEMA_PROMPT}\n\n"
                f"Translate this user question into a single read-only SQL query: '{question}'\n"
                "Return ONLY the raw SQL code. Do not include markdown code block formatting (like ```sql)."
            )
            
            response = client.chat.completions.create(
                model="gemini-1.5-flash",
                messages=[{"role": "user", "content": translation_prompt}],
                temperature=0.0
            )
            sql = response.choices[0].message.content.strip()
            
            # Clean up potential markdown formatting in output
            sql = sql.replace("```sql", "").replace("```", "").strip()
            
            # Step 2: Execute SQL
            cols, rows = CopilotService._execute_sql(db, sql)
            
            # Step 3: Explanation
            explanation_prompt = (
                f"You are a retail intelligence assistant. The user asked: '{question}'\n"
                f"We executed the SQL: {sql}\n"
                f"And received this database response data (first 25 rows): {rows[:25]}\n\n"
                "Summarize these findings and answer the user's question clearly. Use bullet points and dollar formatting if applicable."
            )
            
            exp_response = client.chat.completions.create(
                model="gemini-1.5-flash",
                messages=[{"role": "user", "content": explanation_prompt}],
                temperature=0.5
            )
            explanation = exp_response.choices[0].message.content.strip()
            
            return {
                "question": question,
                "sql_query": sql,
                "explanation": explanation,
                "columns": cols,
                "data": rows
            }
        except Exception as e:
            # Fallback to local rule engine if OpenAI fails during runtime
            print(f"OpenAI service failed: {e}. Executing offline fallback query engine...")
            return CopilotService.ask_copilot(db, f"{question} --force-fallback")
