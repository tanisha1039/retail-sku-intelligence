import os
import sys
import pandas as pd
from sqlalchemy import create_engine

# Add parent directory to imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATABASE_URL = os.getenv(
    "DATABASE_URL", "sqlite:///backend/sku_db.db"
)

# Check if SQLite file exists in root or backend folder
db_file = DATABASE_URL.replace("sqlite:///", "")
if not os.path.exists(db_file) and os.path.exists("backend/sku_db.db"):
    DATABASE_URL = "sqlite:///backend/sku_db.db"

print(f"Connecting to database at {DATABASE_URL}...")
engine = create_engine(DATABASE_URL)

export_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data_exports")
os.makedirs(export_dir, exist_ok=True)

tables = ["products", "inventory", "sales", "promotions", "sku_health", "kpi_metrics"]

for table in tables:
    try:
        df = pd.read_sql_table(table, con=engine)
        csv_path = os.path.join(export_dir, f"{table}.csv")
        df.to_csv(csv_path, index=False)
        print(f"Successfully exported {table} table ({len(df)} rows) to {csv_path}")
    except Exception as e:
        print(f"Could not export table '{table}': {e}")
