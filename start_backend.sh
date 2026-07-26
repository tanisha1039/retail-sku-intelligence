#!/bin/bash

# Exit on any error
set -e

echo "=== Starting Retail SKU Intelligence Platform Backend Setup ==="

# Navigate to backend directory
cd backend

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment (venv)..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install requirements
echo "Installing Python dependencies (this might take a few moments)..."
pip install --upgrade pip
pip install -r requirements.txt

# Try installing optional heavy ML engines but don't fail if compile tools are missing
echo "Attempting to install compiled ML engines (prophet, xgboost)..."
pip install prophet xgboost || echo "WARNING: Native C++ packages (Prophet/XGBoost) failed to compile. The platform will run in optimized statistical fallback mode."

# Force numpy<2 to avoid NumPy 2.0 binary incompatibility with pandas
echo "Enforcing NumPy version < 2.0 for Pandas compatibility..."
pip install "numpy<2"

# Run database seeder to generate 100 SKUs and history
echo "Running database seeder..."
export DATABASE_URL="sqlite:///./sku_db.db"
export SEED_NUM_SKUS=100
export SEED_HISTORY_DAYS=180
python generate_data.py

# Run ML pipeline to populate classifications, forecasts, and recommendations
echo "Initializing ML and analytical pipelines (this fits Prophet and Random Forest models)..."
PYTHONPATH=.. python -c "from backend.app.main import execute_pipeline; execute_pipeline()"

# Start FastAPI application
echo "Starting FastAPI Backend Server on http://localhost:8000..."
PYTHONPATH=.. uvicorn app.main:app --reload --port 8000
