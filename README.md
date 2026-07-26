# Retail SKU Intelligence Platform

An AI-powered, production-grade full-stack platform designed to help retailers optimize stock performance, predict stockouts, simulate markdown discount schedules, identify dead stock, and query inventory insights using a Natural Language Copilot interface.

---

## 1. Project Overview

The **Retail SKU Intelligence Platform** automates SKU performance categorization and recommendation generation. The platform continuously monitors inventories, classifies SKUs into five distinct health states, and recommends targeted mitigation actions:
1. **OVERSTOCK** &rarr; Markdown discount simulations (maximizing profit).
2. **UNDERSTOCK** &rarr; Automatic safety-stock-adjusted reorder volumes.
3. **HEALTHY** &rarr; No action required.
4. **DEAD STOCK** &rarr; Clearance liquidation campaigns (idle for >= 60 days).
5. **STOCKOUT RISK** &rarr; Urgent replenishment directives (high probability of early depletion).

---

## 2. Architecture Diagram

```mermaid
graph TD
    User([Retail Manager]) <--> |React Web App| FE[Vite + React Frontend]
    FE <--> |JSON APIs| BE[FastAPI Backend]
    BE <--> |SQLAlchemy ORM| DB[(PostgreSQL Database)]
    
    subgraph Machine Learning & Analytics Pipelines
        BE --> |Sales History| FS[Forecast Service: Prophet]
        BE --> |Current Stock / Forecast| HS[Health Engine: Ratio Analysis]
        BE --> |Last Sale Date| DS[Dead Stock Engine: Idle Detection]
        BE --> |Lead Time / Velocity| SS[Stockout Risk Engine: Random Forest]
        BE --> |Elasticities / Prices| MS[Markdown Service: XGBoost Simulation]
        BE --> |Forecast / Safety Buffer| RS[Reorder Engine: Safety Buffer Qty]
        BE --> |Metrics Aggregator| KPI[KPI Engine: Performance Metrics]
    end

    subgraph AI Copilot Layer
        BE <--> |NL to SQL & Explanation| OpenAI[OpenAI / Azure LLM Service]
        OpenAI <--> |SQL Translation| SQL[Safe SQL Execution Engine]
    end
```

---

## 3. Database Schema

The database consists of 11 core tables managed via SQLAlchemy:

```
 products                        inventory                        sales
----------------               ----------------                -------------
 sku_id (PK, String)    <----   sku_id (FK, Unique)     <----   sku_id (FK)
 sku_name (String)              current_stock (Int)             sale_date (Date)
 category (String)              warehouse_stock (Int)           units_sold (Int)
 brand (String)                 last_updated (DateTime)         revenue (Float)
 cost_price (Float)                                             selling_price (Float)
 selling_price (Float)

 promotions                      forecasts                        sku_health
-----------------               ---------------                -------------
 promotion_id (PK)              forecast_id (PK)                health_id (PK)
 sku_id (FK)            <----   sku_id (FK)             <----   sku_id (FK, Unique)
 discount_pct (Float)           forecast_date (Date)            status (String)
 start_date (Date)              predicted_demand (Float)        inventory_ratio (Float)
 end_date (Date)                                                excess_units (Int)
                                                                shortage_units (Int)

 markdown_recommendations        reorder_recommendations          dead_stock
--------------------------      --------------------------     ------------
 id (PK)                         id (PK)                        id (PK)
 sku_id (FK)            <----    sku_id (FK)            <----   sku_id (FK)
 recommended_discount (Float)    recommended_qty (Int)          days_idle (Int)
 expected_units_sold (Int)       expected_stockout (Date)       inventory_value (Float)
 expected_profit (Float)
```

---

## 4. API Documentation

| Endpoint | Method | Description | Response Schema |
| :--- | :--- | :--- | :--- |
| `/dashboard/summary` | GET | Aggregated health category counts. | `{ healthy_skus, overstock_skus, ... }` |
| `/dashboard/kpis` | GET | Global platform performance indicators. | `[{ metric_name, metric_value }]` |
| `/sku/{sku_id}` | GET | Detailed SKU profile, risk levels, and forecasts. | `SKUDetailResponse` |
| `/skus` | GET | List and filter SKUs. | `[{ sku_id, sku_name, status, ... }]` |
| `/recommendations/markdowns` | GET | Markdown discount recommendations. | `[MarkdownRecommendation]` |
| `/recommendations/reorders` | GET | Suggested reorder quantities. | `[ReorderRecommendation]` |
| `/recommendations/dead-stock` | GET | Idle stock listing and asset value. | `[DeadStock]` |
| `/copilot/chat` | POST | Query database using Natural Language. | `{ question, sql_query, explanation, data }` |
| `/ml/trigger` | POST | Asynchronously trigger all ML pipelines. | `{ status, message }` |

---

## 5. Machine Learning Pipelines

1. **Demand Forecasting (Prophet)**:
   Estimates daily/cumulative demand for the upcoming 7, 30, and 90 days based on historical sales transaction trends. Includes a statistical EMA fallback if Prophet compilation is restricted.
2. **Stockout Risk Classifier (Random Forest)**:
   Predicts risk levels (`LOW`, `MEDIUM`, `HIGH`) and depletion probabilities by learning relationships between current stocks, category lead times, daily sales velocity, and days of inventory.
3. **Markdown Optimizer (XGBoost)**:
   Models price elasticities and category sales volumes under 5 different discount levels (5% to 25%) to recommend markdowns that clear overstocked inventory while maximizing expected profits.

---

## 6. Docker Setup & Guide

### Prerequisites
- Docker installed on your host.
- Docker Compose installed on your host.

### Startup Steps

1. **Clone/Navigate to Project Workspace**:
   ```bash
   cd /Users/tanishad/Desktop/SKU
   ```

2. **Configure OpenAI API Key (Optional)**:
   Provide an OpenAI API key in your terminal environment if you wish to use the online LLM translator:
   ```bash
   export OPENAI_API_KEY="your-openai-api-key"
   ```
   *Note: If no API key is provided, the platform automatically switches to an intelligent regex-based query analyzer that runs real SQL statements offline, keeping the Copilot fully functional.*

3. **Spin Up Containers**:
   ```bash
   docker-compose up --build
   ```

4. **Verify Application Ports**:
   - **React Frontend**: `http://localhost:3000`
   - **FastAPI Backend (Swagger API Docs)**: `http://localhost:8000/docs`
   - **PostgreSQL Database**: Port `5432`

*Note: On container start, the system automatically builds the PostgreSQL database schemas and runs `generate_data.py` to seed 100 SKUs and 180 days of transaction history. To execute the ML learning and forecasting models, simply click **"Refresh Analytics Engine"** in the top bar of the frontend.*

---

## 7. Local Development Workflow

To work on backend/frontend code outside Docker containers:

### Running FastAPI Backend Locally
1. Propose virtual environment creation and installation:
   ```bash
   cd backend
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
2. Run data seeder (defaults to local SQLite `sku_db.db` if PostgreSQL is not active):
   ```bash
   export DATABASE_URL="sqlite:///sku_db.db"
   python generate_data.py
   ```
3. Run dev server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

### Running React Frontend Locally
1. Propose dependency installation:
   ```bash
   cd frontend
   npm install
   ```
2. Start dev server:
   ```bash
   npm run dev
   ```
   Open `http://localhost:5173` to interact with the frontend.
