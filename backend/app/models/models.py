from sqlalchemy import Column, Integer, String, Float, Date, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from backend.app.database.connection import Base

class Product(Base):
    __tablename__ = "products"

    sku_id = Column(String, primary_key=True, index=True)
    sku_name = Column(String, nullable=False)
    category = Column(String, nullable=False, index=True)
    brand = Column(String, nullable=False)
    cost_price = Column(Float, nullable=False)
    selling_price = Column(Float, nullable=False)

    # Relationships
    inventory = relationship("Inventory", back_populates="product", uselist=False, cascade="all, delete-orphan")
    sales = relationship("Sale", back_populates="product", cascade="all, delete-orphan")
    promotions = relationship("Promotion", back_populates="product", cascade="all, delete-orphan")
    forecasts = relationship("Forecast", back_populates="product", cascade="all, delete-orphan")
    health = relationship("SKUHealth", back_populates="product", uselist=False, cascade="all, delete-orphan")
    markdown_recommendations = relationship("MarkdownRecommendation", back_populates="product", cascade="all, delete-orphan")
    reorder_recommendations = relationship("ReorderRecommendation", back_populates="product", cascade="all, delete-orphan")
    dead_stock = relationship("DeadStock", back_populates="product", cascade="all, delete-orphan")
    risk_predictions = relationship("RiskPrediction", back_populates="product", cascade="all, delete-orphan")


class Inventory(Base):
    __tablename__ = "inventory"

    inventory_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False, unique=True)
    current_stock = Column(Integer, nullable=False, default=0)
    warehouse_stock = Column(Integer, nullable=False, default=0)
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    product = relationship("Product", back_populates="inventory")


class Sale(Base):
    __tablename__ = "sales"

    sale_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False)
    sale_date = Column(Date, nullable=False, index=True)
    units_sold = Column(Integer, nullable=False)
    revenue = Column(Float, nullable=False)
    selling_price = Column(Float, nullable=False)

    product = relationship("Product", back_populates="sales")


class Promotion(Base):
    __tablename__ = "promotions"

    promotion_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False)
    discount_percentage = Column(Float, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)

    product = relationship("Product", back_populates="promotions")


class Forecast(Base):
    __tablename__ = "forecasts"

    forecast_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False)
    forecast_date = Column(Date, nullable=False, index=True)
    predicted_demand = Column(Float, nullable=False)

    product = relationship("Product", back_populates="forecasts")


class SKUHealth(Base):
    __tablename__ = "sku_health"

    health_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False, unique=True)
    status = Column(String, nullable=False, index=True)  # OVERSTOCK, UNDERSTOCK, HEALTHY, DEAD STOCK, STOCKOUT RISK
    inventory_ratio = Column(Float, nullable=False)
    excess_units = Column(Integer, nullable=False, default=0)
    shortage_units = Column(Integer, nullable=False, default=0)

    product = relationship("Product", back_populates="health")


class MarkdownRecommendation(Base):
    __tablename__ = "markdown_recommendations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False)
    recommended_discount = Column(Float, nullable=False)
    expected_units_sold = Column(Integer, nullable=False)
    expected_revenue = Column(Float, nullable=False)
    expected_profit = Column(Float, nullable=False)

    product = relationship("Product", back_populates="markdown_recommendations")


class ReorderRecommendation(Base):
    __tablename__ = "reorder_recommendations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False)
    recommended_quantity = Column(Integer, nullable=False)
    expected_stockout_date = Column(Date, nullable=True)

    product = relationship("Product", back_populates="reorder_recommendations")


class DeadStock(Base):
    __tablename__ = "dead_stock"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False)
    days_since_last_sale = Column(Integer, nullable=False)
    inventory_value = Column(Float, nullable=False)

    product = relationship("Product", back_populates="dead_stock")


class RiskPrediction(Base):
    __tablename__ = "risk_predictions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku_id = Column(String, ForeignKey("products.sku_id"), nullable=False)
    risk_level = Column(String, nullable=False)  # LOW, MEDIUM, HIGH
    stockout_probability = Column(Float, nullable=False)

    product = relationship("Product", back_populates="risk_predictions")


class KPIMetric(Base):
    __tablename__ = "kpi_metrics"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    metric_name = Column(String, unique=True, nullable=False, index=True)
    metric_value = Column(Float, nullable=False)
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
