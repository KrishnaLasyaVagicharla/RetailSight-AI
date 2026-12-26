from datetime import date, datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth & Users ---
class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=4, max_length=128)


class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    preferred_language: str = "en"
    store_id: Optional[int] = None


class UserAdminCreate(UserRegister):
    role: str = Field(default="employee", pattern="^(admin|employee)$")


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = Field(default=None, pattern="^(admin|employee)$")
    store_id: Optional[int] = None
    preferred_language: Optional[str] = None
    is_active: Optional[bool] = None


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: str
    store_id: Optional[int] = None
    preferred_language: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Stores & Shelves ---
class StoreCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=40)
    address: str = ""
    city: str = ""
    manager_name: str = ""


class StoreUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    manager_name: Optional[str] = None
    is_active: Optional[bool] = None


class ShelfCreate(BaseModel):
    store_id: int
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=1, max_length=40)
    aisle: str = ""
    section: str = ""
    capacity: int = Field(default=30, ge=1, le=5000)


class ShelfUpdate(BaseModel):
    name: Optional[str] = None
    aisle: Optional[str] = None
    section: Optional[str] = None
    capacity: Optional[int] = Field(default=None, ge=1, le=5000)
    condition_status: Optional[str] = None


class ShelfOut(ORMModel):
    id: int
    store_id: int
    name: str
    code: str
    aisle: str
    section: str
    capacity: int
    reference_image_path: Optional[str] = None
    condition_status: str
    last_inspected_at: Optional[datetime] = None
    created_at: datetime


class StoreOut(ORMModel):
    id: int
    name: str
    code: str
    address: str
    city: str
    manager_name: str
    is_active: bool
    created_at: datetime
    shelf_count: int = 0
    employee_count: int = 0


class ShelfMappingCreate(BaseModel):
    shelf_id: int
    product_id: int
    expected_quantity: int = Field(default=10, ge=1, le=1000)
    position_zone: str = "Middle"


# --- Products ---
class ProductCreate(BaseModel):
    sku: str = Field(min_length=2, max_length=60)
    barcode: Optional[str] = None
    name: str = Field(min_length=2, max_length=160)
    brand: str = ""
    category: str = Field(min_length=2, max_length=80)
    description: str = ""
    price: float = Field(ge=0.0)
    unit: str = "unit"
    image_url: Optional[str] = None
    min_stock_threshold: int = Field(default=10, ge=0, le=10000)
    initial_quantity: int = Field(default=0, ge=0)
    store_id: Optional[int] = None
    shelf_id: Optional[int] = None


class ProductUpdate(BaseModel):
    barcode: Optional[str] = None
    name: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = Field(default=None, ge=0.0)
    unit: Optional[str] = None
    image_url: Optional[str] = None
    min_stock_threshold: Optional[int] = Field(default=None, ge=0)
    is_active: Optional[bool] = None


class ProductOut(ORMModel):
    id: int
    sku: str
    barcode: Optional[str] = None
    name: str
    brand: str
    category: str
    description: str
    price: float
    unit: str
    image_url: Optional[str] = None
    min_stock_threshold: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Inventory ---
class InventoryAdjustRequest(BaseModel):
    quantity_change: int
    transaction_type: str = Field(default="adjustment", pattern="^(restock|adjustment|sale|audit|damage)$")
    notes: str = ""
    update_visible_qty: Optional[int] = Field(default=None, ge=0)
    min_stock_threshold: Optional[int] = Field(default=None, ge=0)


# --- Detection Verification ---
class DetectionVerifyRequest(BaseModel):
    product_id: Optional[int] = None
    detected_label: Optional[str] = None
    detected_category: Optional[str] = None
    detected_brand: Optional[str] = None
    is_misplaced: Optional[bool] = None
    is_damaged: Optional[bool] = None
    is_verified: bool = True


# --- Comparisons ---
class ComparisonCreateRequest(BaseModel):
    before_inspection_id: int
    after_inspection_id: int
    shelf_id: Optional[int] = None


# --- Alerts ---
class AlertStatusUpdate(BaseModel):
    status: str = Field(pattern="^(pending|read|resolved)$")


class ManualDamageReport(BaseModel):
    store_id: int
    shelf_id: Optional[int] = None
    product_id: Optional[int] = None
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    severity: str = Field(default="high", pattern="^(critical|high|medium|low)$")


# --- Tasks ---
class TaskCreate(BaseModel):
    store_id: Optional[int] = None
    shelf_id: Optional[int] = None
    alert_id: Optional[int] = None
    assigned_to_id: Optional[int] = None
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    priority: str = Field(default="Medium", pattern="^(High|Medium|Low)$")
    due_date: Optional[datetime] = None


class TaskStatusUpdate(BaseModel):
    status: str = Field(pattern="^(pending|in_progress|completed)$")
    assigned_to_id: Optional[int] = None
    resolution_note: Optional[str] = Field(default=None, max_length=500)


# --- Expiry & Pricing ---
class ExpiryCreate(BaseModel):
    store_id: int
    shelf_id: Optional[int] = None
    product_id: int
    batch_code: str = ""
    manufacturing_date: Optional[date] = None
    expiry_date: date
    ocr_extracted_text: str = ""
    notes: str = ""


class ExpiryVerifyUpdate(BaseModel):
    verification_status: str = Field(pattern="^(pending|verified|rejected)$")
    expiry_date: Optional[date] = None
    manufacturing_date: Optional[date] = None
    notes: Optional[str] = None


class PriceRecordCreate(BaseModel):
    store_id: int
    shelf_id: Optional[int] = None
    product_id: int
    extracted_price: float = Field(ge=0.0)
    ocr_extracted_text: str = ""
    notes: str = ""


class PriceVerifyUpdate(BaseModel):
    verification_status: str = Field(pattern="^(pending|verified|mismatch_confirmed|corrected)$")
    extracted_price: Optional[float] = Field(default=None, ge=0.0)
    update_catalog_price: bool = False
    notes: Optional[str] = None


# --- Reports ---
class ReportGenerateRequest(BaseModel):
    report_type: str = Field(pattern="^(daily|weekly|shelf|inventory|recognition)$")
    store_id: Optional[int] = None
    shelf_id: Optional[int] = None
    inspection_id: Optional[int] = None
    title: Optional[str] = None


# --- Settings ---
class SettingsUpdate(BaseModel):
    values: dict[str, Any]


# --- CCTV Monitoring (Demo Mode) ---
class CCTVCameraUpdate(BaseModel):
    is_online: Optional[bool] = None
    monitoring_enabled: Optional[bool] = None


class CCTVAssignTaskRequest(BaseModel):
    assigned_to_id: int
    priority: Optional[str] = Field(default=None, pattern="^(High|Medium|Low)$")
    notes: Optional[str] = Field(default=None, max_length=500)


class CCTVEventStatusUpdate(BaseModel):
    status: str = Field(pattern="^(pending|in_progress|completed)$")
    resolution_note: Optional[str] = Field(default=None, max_length=500)


class CCTVSimulateRequest(BaseModel):
    camera_id: Optional[int] = None
    issue_type: Optional[str] = Field(default=None, pattern="^(low_stock|empty_shelf|misplaced|unorganized|normal)$")


# --- AI Assistant Message Controls ---
class AssistantFeedbackRequest(BaseModel):
    rating: Optional[str] = Field(default=None, pattern="^(up|down)$")


class AssistantEditRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    language: Optional[str] = Field(default=None, pattern="^(en|te|hi)$")


# --- Forgot / Reset Password ---
class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=6, max_length=128)
    confirm_password: str = Field(min_length=6, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)
    confirm_new_password: str = Field(min_length=1, max_length=128)


# --- Real RTSP CCTV Integration ---
class RealCCTVCameraCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    location: str = Field(min_length=2, max_length=160)
    rtsp_url: str = Field(min_length=7, max_length=500)
    username: Optional[str] = Field(default="", max_length=120)
    password: Optional[str] = Field(default="", max_length=256)
    store_id: Optional[int] = None
    shelf_id: Optional[int] = None
    section: Optional[str] = Field(default="", max_length=80)
    rack: Optional[str] = Field(default="", max_length=60)
    aisle: Optional[str] = Field(default="", max_length=60)
    frame_interval_sec: int = Field(default=30, ge=5, le=3600)
    confidence_threshold: float = Field(default=0.55, ge=0.2, le=0.98)


class RealCCTVCameraUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    location: Optional[str] = Field(default=None, min_length=2, max_length=160)
    rtsp_url: Optional[str] = Field(default=None, min_length=7, max_length=500)
    username: Optional[str] = Field(default=None, max_length=120)
    password: Optional[str] = Field(default=None, max_length=256)
    clear_credentials: bool = False
    store_id: Optional[int] = None
    shelf_id: Optional[int] = None
    section: Optional[str] = Field(default=None, max_length=80)
    rack: Optional[str] = Field(default=None, max_length=60)
    aisle: Optional[str] = Field(default=None, max_length=60)
    frame_interval_sec: Optional[int] = Field(default=None, ge=5, le=3600)
    confidence_threshold: Optional[float] = Field(default=None, ge=0.2, le=0.98)
    is_enabled: Optional[bool] = None


class RealCCTVAssignRequest(BaseModel):
    assigned_to_id: int
    priority: Optional[str] = Field(default=None, pattern="^(High|Medium|Low)$")
    notes: Optional[str] = Field(default=None, max_length=500)


class RealCCTVEventStatusUpdate(BaseModel):
    status: str = Field(pattern="^(pending|in_progress|completed)$")
    resolution_note: Optional[str] = Field(default=None, max_length=500)
