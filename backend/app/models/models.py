from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def utcnow():
    return datetime.now(timezone.utc)


class Store(Base):
    __tablename__ = "stores"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    code = Column(String(40), unique=True, nullable=False, index=True)
    address = Column(String(255), default="")
    city = Column(String(100), default="")
    manager_name = Column(String(120), default="")
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    shelves = relationship("Shelf", back_populates="store", cascade="all, delete-orphan")
    users = relationship("User", back_populates="store")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(180), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="employee", index=True)  # admin | employee
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="SET NULL"), nullable=True)
    preferred_language = Column(String(20), default="en", nullable=False)  # en | hi | te
    token_version = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    store = relationship("Store", back_populates="users")


class Shelf(Base):
    __tablename__ = "shelves"
    __table_args__ = (UniqueConstraint("store_id", "code", name="uq_shelf_store_code"),)

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    code = Column(String(40), nullable=False, index=True)
    aisle = Column(String(40), default="")
    section = Column(String(80), default="")
    capacity = Column(Integer, default=30, nullable=False)
    reference_image_path = Column(String(500), nullable=True)
    condition_status = Column(String(30), default="Good", nullable=False)  # Good | Needs Attention | Critical
    last_inspected_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    store = relationship("Store", back_populates="shelves")
    mappings = relationship("ShelfProductMapping", back_populates="shelf", cascade="all, delete-orphan")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(60), unique=True, nullable=False, index=True)
    barcode = Column(String(80), nullable=True, index=True)
    name = Column(String(160), nullable=False, index=True)
    brand = Column(String(100), default="", index=True)
    category = Column(String(80), nullable=False, index=True)
    description = Column(Text, default="")
    price = Column(Float, nullable=False, default=0.0)
    unit = Column(String(40), default="unit")
    image_url = Column(String(500), nullable=True)
    min_stock_threshold = Column(Integer, default=10, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ShelfProductMapping(Base):
    __tablename__ = "shelf_product_mappings"
    __table_args__ = (UniqueConstraint("shelf_id", "product_id", name="uq_shelf_product"),)

    id = Column(Integer, primary_key=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    expected_quantity = Column(Integer, default=10, nullable=False)
    position_zone = Column(String(60), default="Middle")  # Left | Center | Right | Top | Middle | Bottom
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    shelf = relationship("Shelf", back_populates="mappings")
    product = relationship("Product")


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (UniqueConstraint("store_id", "shelf_id", "product_id", name="uq_inv_store_shelf_prod"),)

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    registered_quantity = Column(Integer, default=0, nullable=False)  # Warehouse/system verified stock
    estimated_visible_quantity = Column(Integer, default=0, nullable=False)  # Visual shelf estimate
    min_stock_threshold = Column(Integer, default=10, nullable=False)
    availability_status = Column(String(30), default="In Stock", nullable=False)  # In Stock | Low Stock | Out of Stock
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    store = relationship("Store")
    shelf = relationship("Shelf")
    product = relationship("Product")


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    transaction_type = Column(String(40), nullable=False)  # restock | adjustment | sale | audit | damage
    quantity_change = Column(Integer, nullable=False)
    previous_quantity = Column(Integer, nullable=False)
    new_quantity = Column(Integer, nullable=False)
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    product = relationship("Product")
    user = relationship("User")


class ShelfInspection(Base):
    __tablename__ = "shelf_inspections"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    source_type = Column(String(30), default="image", nullable=False)  # image | video | webcam | demo
    original_image_path = Column(String(500), nullable=True)
    annotated_image_path = Column(String(500), nullable=True)
    video_path = Column(String(500), nullable=True)
    condition_status = Column(String(30), default="Good", nullable=False)  # Good | Needs Attention | Critical
    total_detected = Column(Integer, default=0, nullable=False)
    empty_spaces_count = Column(Integer, default=0, nullable=False)
    partial_empty_count = Column(Integer, default=0, nullable=False)
    misplaced_count = Column(Integer, default=0, nullable=False)
    coverage_ratio = Column(Float, default=1.0, nullable=False)
    detection_engine = Column(String(80), default="opencv_fallback", nullable=False)
    ocr_engine = Column(String(80), default="unavailable", nullable=False)
    is_demo_data = Column(Boolean, default=False, nullable=False)
    summary = Column(Text, default="")
    recommendations_json = Column(Text, default="[]")
    metadata_json = Column(Text, default="{}")
    processing_time_ms = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    store = relationship("Store")
    shelf = relationship("Shelf")
    user = relationship("User")
    detections = relationship("DetectedProduct", back_populates="inspection", cascade="all, delete-orphan")


class DetectedProduct(Base):
    __tablename__ = "detected_products"

    id = Column(Integer, primary_key=True, index=True)
    inspection_id = Column(Integer, ForeignKey("shelf_inspections.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    detected_label = Column(String(160), nullable=False)
    detected_category = Column(String(80), default="Unclassified")
    detected_brand = Column(String(100), nullable=True)
    ocr_text = Column(Text, default="")
    confidence = Column(Float, default=0.0, nullable=False)
    bbox_x1 = Column(Integer, default=0)
    bbox_y1 = Column(Integer, default=0)
    bbox_x2 = Column(Integer, default=0)
    bbox_y2 = Column(Integer, default=0)
    zone = Column(String(40), default="Center")
    is_misplaced = Column(Boolean, default=False, nullable=False)
    is_empty_region = Column(Boolean, default=False, nullable=False)
    is_damaged = Column(Boolean, default=False, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    verified_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    crop_image_path = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    inspection = relationship("ShelfInspection", back_populates="detections")
    product = relationship("Product")


class ShelfComparison(Base):
    __tablename__ = "shelf_comparisons"

    id = Column(Integer, primary_key=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    before_inspection_id = Column(Integer, ForeignKey("shelf_inspections.id", ondelete="CASCADE"), nullable=False)
    after_inspection_id = Column(Integer, ForeignKey("shelf_inspections.id", ondelete="CASCADE"), nullable=False)
    diff_image_path = Column(String(500), nullable=True)
    count_delta = Column(Integer, default=0, nullable=False)
    change_score = Column(Float, default=0.0, nullable=False)
    condition_change = Column(String(80), default="")
    changes_json = Column(Text, default="[]")
    ai_summary = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    shelf = relationship("Shelf")
    before_inspection = relationship("ShelfInspection", foreign_keys=[before_inspection_id])
    after_inspection = relationship("ShelfInspection", foreign_keys=[after_inspection_id])


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    inspection_id = Column(Integer, ForeignKey("shelf_inspections.id", ondelete="SET NULL"), nullable=True)
    alert_type = Column(String(40), nullable=False, index=True)  # empty_shelf | low_stock | expiry | price_mismatch | misplaced | damaged
    severity = Column(String(20), nullable=False, default="medium", index=True)  # critical | high | medium | low
    status = Column(String(20), nullable=False, default="pending", index=True)  # pending | read | resolved
    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    is_demo_data = Column(Boolean, default=False, nullable=False)
    resolved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    store = relationship("Store")
    shelf = relationship("Shelf")
    product = relationship("Product")


class RestockingTask(Base):
    __tablename__ = "restocking_tasks"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_id = Column(Integer, ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    assigned_to_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    current_visible_qty = Column(Integer, default=0, nullable=False)
    registered_qty = Column(Integer, default=0, nullable=False)
    min_threshold = Column(Integer, default=10, nullable=False)
    suggested_qty = Column(Integer, default=0, nullable=False)
    priority = Column(String(20), default="Medium", nullable=False)  # High | Medium | Low
    reason = Column(Text, default="")
    status = Column(String(20), default="pending", nullable=False, index=True)  # pending | in_progress | completed
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    store = relationship("Store")
    shelf = relationship("Shelf")
    product = relationship("Product")
    assigned_to = relationship("User")


class EmployeeTask(Base):
    __tablename__ = "employee_tasks"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True)
    alert_id = Column(Integer, ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    assigned_to_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    priority = Column(String(20), default="Medium", nullable=False)  # High | Medium | Low
    status = Column(String(20), default="pending", nullable=False, index=True)  # pending | in_progress | completed
    due_date = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    store = relationship("Store")
    shelf = relationship("Shelf")
    assigned_to = relationship("User", foreign_keys=[assigned_to_id])
    created_by = relationship("User", foreign_keys=[created_by_id])


class AIConversation(Base):
    __tablename__ = "ai_conversations"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(80), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    inspection_id = Column(Integer, ForeignKey("shelf_inspections.id", ondelete="SET NULL"), nullable=True)
    role = Column(String(20), nullable=False)  # user | assistant
    message = Column(Text, nullable=False)
    language = Column(String(20), default="en", nullable=False)
    image_path = Column(String(500), nullable=True)
    sources_json = Column(Text, default="[]")
    mode = Column(String(40), default="local_grounded", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True)
    generated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    report_type = Column(String(40), nullable=False)  # daily | weekly | shelf | inventory | recognition
    title = Column(String(200), nullable=False)
    file_path = Column(String(500), nullable=False)
    parameters_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    store = relationship("Store")
    shelf = relationship("Shelf")
    generated_by = relationship("User")


class ExpiryRecord(Base):
    __tablename__ = "expiry_records"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    inspection_id = Column(Integer, ForeignKey("shelf_inspections.id", ondelete="SET NULL"), nullable=True)
    batch_code = Column(String(80), default="")
    manufacturing_date = Column(Date, nullable=True)
    expiry_date = Column(Date, nullable=False, index=True)
    ocr_extracted_text = Column(Text, default="")
    verification_status = Column(String(30), default="pending", nullable=False)  # pending | verified | rejected
    verified_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, default="")
    is_demo_data = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    store = relationship("Store")
    shelf = relationship("Shelf")
    product = relationship("Product")


class PriceVerificationRecord(Base):
    __tablename__ = "price_verification_records"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    inspection_id = Column(Integer, ForeignKey("shelf_inspections.id", ondelete="SET NULL"), nullable=True)
    registered_price = Column(Float, nullable=False)
    extracted_price = Column(Float, nullable=False)
    price_difference = Column(Float, nullable=False, default=0.0)
    is_mismatch = Column(Boolean, default=False, nullable=False, index=True)
    ocr_extracted_text = Column(Text, default="")
    verification_status = Column(String(30), default="pending", nullable=False)  # pending | verified | mismatch_confirmed | corrected
    verified_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, default="")
    is_demo_data = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    store = relationship("Store")
    shelf = relationship("Shelf")
    product = relationship("Product")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key = Column(String(100), primary_key=True)
    value_json = Column(Text, nullable=False, default="{}")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CCTVCamera(Base):
    """Demo-mode CCTV camera feed definitions kept separate from core business records."""
    __tablename__ = "cctv_cameras"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True, index=True)
    camera_code = Column(String(30), unique=True, nullable=False, index=True)  # e.g., CAM-01
    name = Column(String(120), nullable=False)  # e.g., Camera 01 – Snacks Section
    section = Column(String(80), nullable=False)  # Snacks | Beverages | Dairy | Cosmetics
    location = Column(String(160), nullable=False)  # e.g., Aisle 1 • Snacks & Biscuits Bay
    preview_image_url = Column(String(500), nullable=False)
    is_online = Column(Boolean, default=True, nullable=False)
    monitoring_enabled = Column(Boolean, default=True, nullable=False)
    last_activity_at = Column(DateTime(timezone=True), default=utcnow, nullable=True)
    is_demo_data = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    store = relationship("Store")
    shelf = relationship("Shelf")
    events = relationship("CCTVEvent", back_populates="camera", cascade="all, delete-orphan")


class CCTVEvent(Base):
    """Simulated automatic AI shelf monitoring events for Demo Mode."""
    __tablename__ = "cctv_events"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cctv_cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_to_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_task_id = Column(Integer, ForeignKey("employee_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    issue_type = Column(String(40), nullable=False, index=True)  # low_stock | empty_shelf | misplaced | unorganized | normal
    severity = Column(String(20), nullable=False, default="medium", index=True)  # critical | high | medium | low | info
    status = Column(String(20), nullable=False, default="pending", index=True)  # pending | in_progress | completed
    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    recommended_action = Column(Text, default="")
    resolution_note = Column(Text, default="")
    confidence_label = Column(String(40), default="Simulated")
    overlay_json = Column(Text, default="[]")  # Simulated bounding boxes for preview modal
    is_demo_data = Column(Boolean, default=True, nullable=False)
    detected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    camera = relationship("CCTVCamera", back_populates="events")
    store = relationship("Store")
    shelf = relationship("Shelf")
    assigned_to = relationship("User", foreign_keys=[assigned_to_id])
    assigned_task = relationship("EmployeeTask", foreign_keys=[assigned_task_id])


Index("ix_alerts_status_severity", Alert.status, Alert.severity)
Index("ix_inspections_store_created", ShelfInspection.store_id, ShelfInspection.created_at)
Index("ix_cctv_events_cam_detected", CCTVEvent.camera_id, CCTVEvent.detected_at)


class Notification(Base):
    """Per-user persistent in-app notifications for CCTV monitoring and task updates."""
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    recipient_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_role = Column(String(20), nullable=False, default="admin")  # admin | employee
    notification_type = Column(String(40), nullable=False, index=True)  # cctv_issue | cctv_assigned | task_completed
    cctv_event_id = Column(Integer, ForeignKey("cctv_events.id", ondelete="SET NULL"), nullable=True, index=True)
    task_id = Column(Integer, ForeignKey("employee_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    camera_name = Column(String(120), default="")
    shelf_location = Column(String(160), default="")
    issue_type = Column(String(40), default="")
    severity = Column(String(20), default="medium", nullable=False)  # critical | high | medium | low | info
    title = Column(String(220), nullable=False)
    description = Column(Text, default="")
    recommended_action = Column(Text, default="")
    link_path = Column(String(255), default="/cctv-monitoring", nullable=False)
    dedup_key = Column(String(160), unique=True, nullable=True, index=True)
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    is_demo_data = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    recipient = relationship("User", foreign_keys=[recipient_user_id])


Index("ix_notifications_recipient_read", Notification.recipient_user_id, Notification.is_read)


class AIMessageFeedback(Base):
    """Per-user feedback (thumbs up / down) for AI Assistant responses."""
    __tablename__ = "ai_message_feedback"
    __table_args__ = (UniqueConstraint("message_id", "user_id", name="uq_ai_feedback_msg_user"),)

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    rating = Column(String(10), nullable=False)  # up | down
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class PasswordResetToken(Base):
    """Hashed, single-use, expiring password reset tokens (raw token never persisted)."""
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)  # SHA-256 hex digest
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    used_at = Column(DateTime(timezone=True), nullable=True)
    request_ip = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id])


class RealCCTVCamera(Base):
    """Real RTSP IP camera configuration kept separate from simulated demo cameras."""
    __tablename__ = "real_cctv_cameras"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True, index=True)
    section = Column(String(80), default="")
    rack = Column(String(60), default="")
    aisle = Column(String(60), default="")
    name = Column(String(120), nullable=False)
    location = Column(String(160), nullable=False)
    rtsp_url_sanitized = Column(String(500), nullable=False)  # Never contains plaintext username/password
    encrypted_credentials = Column(Text, nullable=False)  # fernet:v1:... or dpapi:v1:... encrypted JSON blob
    has_credentials = Column(Boolean, default=False, nullable=False)
    frame_interval_sec = Column(Integer, default=30, nullable=False)
    confidence_threshold = Column(Float, default=0.55, nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)
    connection_status = Column(String(30), default="disconnected", nullable=False, index=True)  # disconnected|connecting|connected|reconnecting|error
    last_frame_at = Column(DateTime(timezone=True), nullable=True)
    last_analysis_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, default="")
    reconnect_attempts = Column(Integer, default=0, nullable=False)
    is_demo_data = Column(Boolean, default=False, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    store = relationship("Store")
    shelf = relationship("Shelf")
    events = relationship("RealCCTVEvent", back_populates="camera", cascade="all, delete-orphan")


class RealCCTVEvent(Base):
    """Real RTSP camera AI shelf-monitoring events (distinct from simulated demo events)."""
    __tablename__ = "real_cctv_events"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("real_cctv_cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    store_id = Column(Integer, ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="SET NULL"), nullable=True, index=True)
    inspection_id = Column(Integer, ForeignKey("shelf_inspections.id", ondelete="SET NULL"), nullable=True)
    alert_id = Column(Integer, ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    assigned_to_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_task_id = Column(Integer, ForeignKey("employee_tasks.id", ondelete="SET NULL"), nullable=True)
    issue_type = Column(String(40), nullable=False, index=True)  # empty_shelf|low_stock|misplaced|unorganized|arrangement_change
    severity = Column(String(20), default="medium", nullable=False, index=True)
    confidence = Column(Float, default=0.0, nullable=False)
    section = Column(String(80), default="")
    rack = Column(String(60), default="")
    aisle = Column(String(60), default="")
    product_category = Column(String(80), default="")
    brand = Column(String(100), default="")
    arrangement_change_score = Column(Float, default=0.0)
    status = Column(String(20), default="pending", nullable=False, index=True)  # pending|in_progress|completed
    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    recommended_action = Column(Text, default="")
    resolution_note = Column(Text, default="")
    frame_image_path = Column(String(500), nullable=True)
    annotated_image_path = Column(String(500), nullable=True)
    event_fingerprint = Column(String(160), nullable=False, index=True)
    is_demo_data = Column(Boolean, default=False, nullable=False)
    detected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    camera = relationship("RealCCTVCamera", back_populates="events")
    store = relationship("Store")
    shelf = relationship("Shelf")
    assigned_to = relationship("User", foreign_keys=[assigned_to_id])
    assigned_task = relationship("EmployeeTask", foreign_keys=[assigned_task_id])


Index("ix_real_cctv_events_cam_fp", RealCCTVEvent.camera_id, RealCCTVEvent.event_fingerprint)
