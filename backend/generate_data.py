import os
import sys
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

# Add the parent directory to paths to allow importing from backend.app
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.database.connection import engine, Base, SessionLocal
from backend.app.models.models import Product, Inventory, Sale, Promotion, SKUHealth, KPIMetric, EventCalendar, SKUDecision

# Categories and matching brands/names
CATEGORIES = {
    "Electronics": {
        "brands": ["Sony", "Samsung", "Apple", "Dell", "HP", "Anker"],
        "items": ["Headphones", "Smartwatch", "Laptop", "Charger", "Monitor", "Keyboard", "Mouse", "Speaker", "Phone Case"],
        "price_range": (15, 1200)
    },
    "Fashion": {
        "brands": ["Nike", "Adidas", "Levi's", "Zara", "H&M", "Patagonia"],
        "items": ["T-Shirt", "Jeans", "Sneakers", "Jacket", "Socks", "Hoodie", "Hat", "Backpack", "Sweater"],
        "price_range": (10, 250)
    },
    "Grocery": {
        "brands": ["Nestle", "Heinz", "Quaker", "Kellogg's", "Kraft", "Dole"],
        "items": ["Cereal", "Pasta Sauce", "Oats", "Coffee Beans", "Olive Oil", "Peanut Butter", "Snack Bar", "Green Tea"],
        "price_range": (3, 25)
    },
    "Home": {
        "brands": ["IKEA", "Philips", "Dyson", "Cuisinart", "Pyrex", "Keurig"],
        "items": ["Desk Lamp", "Coffee Maker", "Blender", "Bed Sheets", "Towel Set", "Storage Bin", "Vacuum Cleaner", "Air Purifier"],
        "price_range": (20, 450)
    },
    "Beauty": {
        "brands": ["L'Oreal", "Maybelline", "Clinique", "The Ordinary", "CeraVe", "Estee Lauder"],
        "items": ["Moisturizer", "Cleanser", "Face Serum", "Shampoo", "Conditioner", "Sunscreen", "Lip Balm", "Mascara"],
        "price_range": (8, 90)
    }
}

def generate_synthetic_data(num_skus=1000, history_days=730):
    print(f"Creating database tables (if they do not exist)...")
    Base.metadata.create_all(bind=engine)
    
    db: Session = SessionLocal()
    
    try:
        # Check if products already exist
        existing_count = db.query(Product).count()
        if existing_count > 0:
            print(f"Database already seeded with {existing_count} products. Skipping generation.")
            seed_events(db)
            return

        print(f"Generating {num_skus} products and their initial inventories...")
        products = []
        inventories = []
        
        sku_list = []
        for i in range(1, num_skus + 1):
            sku_id = f"SKU-{i:04d}"
            category = random.choice(list(CATEGORIES.keys()))
            cat_info = CATEGORIES[category]
            brand = random.choice(cat_info["brands"])
            item = random.choice(cat_info["items"])
            sku_name = f"{brand} {item} ({sku_id})"
            
            # Pricing
            min_p, max_p = cat_info["price_range"]
            selling_price = round(random.uniform(min_p, max_p), 2)
            # Cost price is 50% to 80% of selling price
            cost_price = round(selling_price * random.uniform(0.5, 0.8), 2)
            
            product = Product(
                sku_id=sku_id,
                sku_name=sku_name,
                category=category,
                brand=brand,
                cost_price=cost_price,
                selling_price=selling_price
            )
            products.append(product)
            sku_list.append((sku_id, cost_price, selling_price, category))
            
            # Inventory levels: some overstock, some understock, some dead stock (low/zero stock vs high stock)
            # We'll seed inventory levels that match realistic profiles
            rand_profile = random.random()
            if rand_profile < 0.1:  # Stockout/Understock profile
                current_stock = random.randint(0, 10)
                warehouse_stock = random.randint(0, 30)
            elif rand_profile < 0.25: # Overstock profile
                current_stock = random.randint(300, 800)
                warehouse_stock = random.randint(1000, 2500)
            elif rand_profile < 0.35: # Dead stock profile (no sales later, but has stock)
                current_stock = random.randint(50, 200)
                warehouse_stock = random.randint(100, 400)
            else: # Healthy profile
                current_stock = random.randint(40, 150)
                warehouse_stock = random.randint(150, 600)
                
            inventory = Inventory(
                sku_id=sku_id,
                current_stock=current_stock,
                warehouse_stock=warehouse_stock,
                last_updated=datetime.utcnow() - timedelta(days=random.randint(0, 5))
            )
            inventories.append(inventory)
            
        print("Bulk inserting products...")
        db.bulk_save_objects(products)
        db.commit()

        print("Bulk inserting inventories...")
        db.bulk_save_objects(inventories)
        db.commit()

        print(f"Generating sales history for {history_days} days...")
        start_date = datetime.utcnow().date() - timedelta(days=history_days)
        
        sales_records = []
        promotion_records = []
        
        # Build promotions first so that sales can reflect promotions
        print("Generating historical promotions...")
        promotions_to_create = []
        for sku_id, _, _, _ in sku_list:
            # Each SKU gets 2-4 promotions in the past 2 years
            num_promos = random.randint(2, 5)
            for _ in range(num_promos):
                promo_days_offset = random.randint(15, history_days - 15)
                promo_start = start_date + timedelta(days=promo_days_offset)
                duration = random.randint(3, 14)
                promo_end = promo_start + timedelta(days=duration)
                
                promo = Promotion(
                    sku_id=sku_id,
                    discount_percentage=random.choice([0.05, 0.10, 0.15, 0.20, 0.25, 0.30]),
                    start_date=promo_start,
                    end_date=promo_end
                )
                promotions_to_create.append(promo)
                
        db.bulk_save_objects(promotions_to_create)
        db.commit()
        
        # Reload promotions to map discounts during sales generation
        all_promos = db.query(Promotion).all()
        promo_map = {}
        for p in all_promos:
            if p.sku_id not in promo_map:
                promo_map[p.sku_id] = []
            promo_map[p.sku_id].append((p.start_date, p.end_date, p.discount_percentage))
            
        print("Generating daily sales transactions (optimized with NumPy/Pandas logic)...")
        # To avoid massive loop overhead, we generate sales dynamically
        # For each SKU, we create a sales trend:
        # - Base velocity (average units sold per day when not on promo): 0.5 to 10
        # - Weekly seasonality (higher sales on Friday/Saturday)
        # - Annual seasonality (higher sales in Nov/Dec, or summer for Beauty/Fashion)
        # - Dead stock SKUs will have sales only in the first 1.5 years and ZERO sales in the last 60+ days.
        
        sales_to_save = []
        
        # Let's pre-generate dates
        dates = [start_date + timedelta(days=d) for d in range(history_days)]
        
        for idx, (sku_id, cost_price, selling_price, category) in enumerate(sku_list):
            if idx % 200 == 0 and idx > 0:
                print(f"Processed {idx} SKUs...")
                
            base_velocity = random.uniform(0.1, 8.0)
            
            # Adjust velocity by category
            if category == "Grocery":
                base_velocity *= 1.5 # high volume
            elif category == "Electronics":
                base_velocity *= 0.5 # lower volume, high ticket
                
            # If SKU is a dead stock candidate (e.g. index 250 to 350, approx 10% of SKUs)
            is_dead_stock_candidate = (250 <= idx < 350)
            
            # Generate sales
            for d_idx, date in enumerate(dates):
                # If dead stock candidate, stop sales 75 days ago
                if is_dead_stock_candidate and (history_days - d_idx) < 75:
                    continue
                    
                # Weekly seasonality: Friday (4), Saturday (5) get a boost
                day_of_week = date.weekday()
                weekday_multiplier = 1.4 if day_of_week in [4, 5] else 0.85
                
                # Annual seasonality: November and December sales boost
                month = date.month
                month_multiplier = 1.6 if month in [11, 12] else 0.9
                
                # Check for active promotions
                discount = 0.0
                if sku_id in promo_map:
                    for s_d, e_d, disc in promo_map[sku_id]:
                        if s_d <= date <= e_d:
                            discount = disc
                            break
                            
                promo_multiplier = 1.0 + (discount * 4.0) # 20% discount gives 1.8x multiplier
                
                # Expected units sold today
                lambda_sales = base_velocity * weekday_multiplier * month_multiplier * promo_multiplier
                
                # Sample units sold from Poisson distribution
                units_sold = np.random.poisson(lambda_sales)
                
                if units_sold > 0:
                    final_selling_price = round(selling_price * (1.0 - discount), 2)
                    revenue = round(units_sold * final_selling_price, 2)
                    
                    sale = Sale(
                        sku_id=sku_id,
                        sale_date=date,
                        units_sold=int(units_sold),
                        revenue=revenue,
                        selling_price=final_selling_price
                    )
                    sales_to_save.append(sale)
                    
                    # Batch inserts to keep memory footprint low
                    if len(sales_to_save) >= 10000:
                        db.bulk_save_objects(sales_to_save)
                        db.commit()
                        sales_to_save = []
                        
        if sales_to_save:
            db.bulk_save_objects(sales_to_save)
            db.commit()
            
        print("Initializing high-level KPI Metrics table...")
        initial_kpis = [
            KPIMetric(metric_name="Inventory Turnover", metric_value=0.0, last_updated=datetime.utcnow()),
            KPIMetric(metric_name="Days Of Inventory", metric_value=0.0, last_updated=datetime.utcnow()),
            KPIMetric(metric_name="Sell Through Rate", metric_value=0.0, last_updated=datetime.utcnow()),
            KPIMetric(metric_name="Gross Margin", metric_value=0.0, last_updated=datetime.utcnow()),
            KPIMetric(metric_name="Markdown ROI", metric_value=0.0, last_updated=datetime.utcnow()),
            KPIMetric(metric_name="Revenue Recovery", metric_value=0.0, last_updated=datetime.utcnow()),
            KPIMetric(metric_name="Stockout Percentage", metric_value=0.0, last_updated=datetime.utcnow()),
            KPIMetric(metric_name="Forecast Accuracy", metric_value=0.0, last_updated=datetime.utcnow()),
            KPIMetric(metric_name="Inventory Utilization", metric_value=0.0, last_updated=datetime.utcnow())
        ]
        db.bulk_save_objects(initial_kpis)
        db.commit()

        seed_events(db)
        print("Database synthetic seeding completed successfully!")
        
    except Exception as e:
        db.rollback()
        print(f"Error seeding database: {e}")
        raise e
    finally:
        db.close()

def seed_events(db: Session):
    print("Seeding event calendar...")
    db.query(EventCalendar).delete()
    
    today = datetime.utcnow().date()
    
    # Define dynamic, relative events
    events = [
        EventCalendar(
            event_name="Black Friday",
            event_type="PROMOTION",
            category="Electronics",
            start_date=today + timedelta(days=5),
            end_date=today + timedelta(days=8),
            expected_demand_multiplier=2.5,
            promotion_restriction=False,
            priority=3
        ),
        EventCalendar(
            event_name="Christmas Sale",
            event_type="HOLIDAY",
            category=None, # Global
            start_date=today + timedelta(days=25),
            end_date=today + timedelta(days=30),
            expected_demand_multiplier=1.8,
            promotion_restriction=False,
            priority=2
        ),
        EventCalendar(
            event_name="Diwali Festival",
            event_type="HOLIDAY",
            category="Home",
            start_date=today + timedelta(days=15),
            end_date=today + timedelta(days=20),
            expected_demand_multiplier=2.0,
            promotion_restriction=False,
            priority=2
        ),
        EventCalendar(
            event_name="New Year Sale",
            event_type="HOLIDAY",
            category=None,
            start_date=today + timedelta(days=32),
            end_date=today + timedelta(days=34),
            expected_demand_multiplier=1.6,
            promotion_restriction=False,
            priority=1
        ),
        EventCalendar(
            event_name="Back to School",
            event_type="SEASONAL",
            category="Fashion",
            start_date=today + timedelta(days=45),
            end_date=today + timedelta(days=55),
            expected_demand_multiplier=1.5,
            promotion_restriction=False,
            priority=1
        ),
        EventCalendar(
            event_name="Summer Sale",
            event_type="SEASONAL",
            category=None,
            start_date=today - timedelta(days=30),
            end_date=today - timedelta(days=20),
            expected_demand_multiplier=1.4,
            promotion_restriction=False,
            priority=1
        ),
        EventCalendar(
            event_name="Eid Al-Fitr",
            event_type="HOLIDAY",
            category="Beauty",
            start_date=today + timedelta(days=60),
            end_date=today + timedelta(days=63),
            expected_demand_multiplier=1.7,
            promotion_restriction=False,
            priority=2
        ),
        EventCalendar(
            event_name="Republic Day Special",
            event_type="HOLIDAY",
            category=None,
            start_date=today + timedelta(days=75),
            end_date=today + timedelta(days=76),
            expected_demand_multiplier=1.3,
            promotion_restriction=True,
            priority=1
        ),
        EventCalendar(
            event_name="Independence Day Clearance",
            event_type="HOLIDAY",
            category=None,
            start_date=today - timedelta(days=10),
            end_date=today - timedelta(days=9),
            expected_demand_multiplier=1.4,
            promotion_restriction=False,
            priority=1
        )
    ]
    db.bulk_save_objects(events)
    db.commit()
    print("Event calendar seeded successfully.")

if __name__ == "__main__":
    # Can adjust number of SKUs and days of history for dev speed
    num_skus = int(os.getenv("SEED_NUM_SKUS", "100"))
    history_days = int(os.getenv("SEED_HISTORY_DAYS", "180"))
    
    print(f"Running data generation script with {num_skus} SKUs and {history_days} days of history...")
    generate_synthetic_data(num_skus=num_skus, history_days=history_days)
