export interface User {
  id: number;
  email: string;
  full_name: string;
  role: 'admin' | 'employee';
  store_id: number | null;
  store_name?: string | null;
  preferred_language: string;
  is_active: boolean;
  created_at: string;
}

export interface Store {
  id: number;
  name: string;
  code: string;
  address: string;
  city: string;
  manager_name: string;
  is_active: boolean;
  shelf_count: number;
  employee_count: number;
  created_at: string;
}

export interface Shelf {
  id: number;
  store_id: number;
  name: string;
  code: string;
  aisle: string;
  section: string;
  capacity: number;
  reference_image_path: string | null;
  condition_status: 'Good' | 'Needs Attention' | 'Critical' | string;
  last_inspected_at: string | null;
  created_at: string;
}

export interface Product {
  id: number;
  sku: string;
  barcode: string | null;
  name: string;
  brand: string;
  category: string;
  description: string;
  price: number;
  unit: string;
  image_url: string | null;
  min_stock_threshold: number;
  is_active: boolean;
}

export interface InventoryItem {
  id: number;
  store_id: number;
  store_name: string;
  shelf_id: number | null;
  shelf_name: string;
  shelf_code: string;
  product_id: number;
  product_name: string;
  sku: string;
  barcode: string | null;
  brand: string;
  category: string;
  price: number;
  unit: string;
  registered_quantity: number;
  estimated_visible_quantity: number;
  min_stock_threshold: number;
  availability_status: string;
  last_verified_at: string | null;
  updated_at: string;
}

export interface Detection {
  id: number;
  inspection_id?: number;
  shelf_name?: string;
  is_demo_data?: boolean;
  product_id: number | null;
  product_name: string | null;
  product_sku: string | null;
  detected_label: string;
  detected_category: string;
  detected_brand: string | null;
  ocr_text: string;
  confidence: number;
  bbox?: number[];
  zone: string;
  is_misplaced: boolean;
  is_damaged: boolean;
  is_verified: boolean;
  needs_review?: boolean;
  inventory_status?: {
    inventory_id: number;
    availability_status: string;
    registered_quantity: number;
    estimated_visible_quantity: number;
    min_stock_threshold: number;
    shelf_id: number | null;
    shelf_name: string | null;
  } | null;
  crop_image_path: string | null;
  created_at: string;
}

export interface ShelfIssue {
  issue_type: string;
  title: string;
  affected_count: number;
  severity: string;
  detection_method: string;
  details: string;
  recommended_action: string;
}

export interface ShelfInspection {
  id: number;
  store_id: number;
  store_name: string;
  shelf_id: number | null;
  shelf_name: string;
  shelf_code: string;
  source_type: string;
  original_image_path: string | null;
  annotated_image_path: string | null;
  video_path: string | null;
  condition_status: string;
  total_detected: number;
  matched_count?: number;
  needs_review_count?: number;
  empty_spaces_count: number;
  partial_empty_count: number;
  misplaced_count: number;
  coverage_ratio: number;
  is_unorganized?: boolean;
  organization_score?: number;
  issues?: ShelfIssue[];
  auto_shelf?: {
    identified: boolean;
    shelf_id: number | null;
    shelf_name: string | null;
    shelf_code?: string;
    confidence: number;
    method: string;
  } | null;
  section_info?: {
    identified: boolean;
    section: string;
    confidence: number;
    method: string;
    evidence?: string[];
  } | null;
  location_info?: {
    aisle: string | null;
    rack: string | null;
    shelf_label: string | null;
    source: string;
  } | null;
  full_frame_ocr_text?: string;
  matched_inventory?: {
    product_id: number;
    product_name: string;
    product_sku?: string;
    confidence: number;
    match_method?: string;
    availability_status: string;
    registered_quantity: number;
    estimated_visible_quantity: number;
    shelf_name?: string | null;
  }[];
  metadata?: Record<string, any>;
  detection_engine: string;
  ocr_engine: string;
  ocr_status?: {
    installed_engine: string;
    enabled: boolean;
    invoked: boolean;
    engine_used: string;
    execution_status: string;
    text_hits: number;
    error: string | null;
    label: string;
  } | null;
  ocr_status_label?: string;
  is_demo_data: boolean;
  summary: string;
  recommendations: string[];
  processing_time_ms: number;
  created_at: string;
  detections?: Detection[];
}

export interface CCTVOverlayBox {
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
  color: string;
}

export interface CCTVModuleLink {
  label: string;
  path: string;
}

export interface CCTVEvent {
  id: number;
  camera_id: number;
  camera_code: string;
  camera_name: string;
  section: string;
  shelf_location: string;
  store_id: number | null;
  shelf_id: number | null;
  shelf_name: string | null;
  assigned_to_id: number | null;
  assigned_to_name: string | null;
  assigned_task_id: number | null;
  assigned_task_status: string | null;
  issue_type: 'low_stock' | 'empty_shelf' | 'misplaced' | 'unorganized' | 'normal' | string;
  severity: 'critical' | 'high' | 'medium' | 'low' | 'info' | string;
  status: 'pending' | 'in_progress' | 'completed' | string;
  title: string;
  description: string;
  recommended_action: string;
  resolution_note: string;
  confidence_label: string;
  overlay: CCTVOverlayBox[];
  related_modules: CCTVModuleLink[];
  is_demo_data: boolean;
  detected_at: string;
  resolved_at: string | null;
}

export interface CCTVCamera {
  id: number;
  store_id: number | null;
  store_name: string;
  shelf_id: number | null;
  shelf_name: string;
  camera_code: string;
  name: string;
  section: string;
  location: string;
  preview_image_url: string;
  is_online: boolean;
  monitoring_enabled: boolean;
  monitoring_status: string;
  active_alerts_count: number;
  latest_issue: CCTVEvent | null;
  last_activity_at: string | null;
  is_demo_data: boolean;
  events?: CCTVEvent[];
}

export interface CCTVOverview {
  demo_mode: boolean;
  demo_label: string;
  role: 'admin' | 'employee';
  summary: {
    total_cameras: number;
    online_cameras: number;
    offline_cameras: number;
    active_alerts: number;
    shelves_requiring_attention: number;
    recently_detected_issues: number;
  };
  cameras: CCTVCamera[];
  events: CCTVEvent[];
  employees: { id: number; full_name: string; role: string; email: string }[];
}

export interface AppNotification {
  id: number;
  recipient_user_id: number;
  recipient_role: 'admin' | 'employee' | string;
  notification_type: 'cctv_issue' | 'cctv_assigned' | 'task_completed' | string;
  cctv_event_id: number | null;
  task_id: number | null;
  camera_name: string;
  shelf_location: string;
  issue_type: string;
  issue_label: string;
  severity: 'critical' | 'high' | 'medium' | 'low' | 'info' | string;
  title: string;
  description: string;
  recommended_action: string;
  link_path: string;
  is_read: boolean;
  read_at: string | null;
  is_demo_data: boolean;
  created_at: string;
}

export interface NotificationsResponse {
  unread_count: number;
  total_count: number;
  items: AppNotification[];
}

export interface RealCCTVCamera {
  id: number;
  name: string;
  location: string;
  rtsp_url: string;
  has_credentials: boolean;
  store_id: number | null;
  store_name: string | null;
  shelf_id: number | null;
  shelf_name: string | null;
  section?: string;
  rack?: string;
  aisle?: string;
  frame_interval_sec: number;
  confidence_threshold: number;
  is_enabled: boolean;
  connection_status: 'disconnected' | 'connecting' | 'connected' | 'reconnecting' | 'error' | string;
  worker_running: boolean;
  last_frame_at: string | null;
  last_analysis_at: string | null;
  last_error: string;
  reconnect_attempts: number;
  is_demo_data: boolean;
  created_at: string;
}

export interface RealCCTVEvent {
  id: number;
  camera_id: number;
  camera_name: string;
  camera_location: string;
  store_id: number | null;
  shelf_id: number | null;
  shelf_name: string | null;
  inspection_id: number | null;
  alert_id: number | null;
  assigned_to_id: number | null;
  assigned_to_name: string | null;
  assigned_task_id: number | null;
  issue_type: string;
  severity: string;
  confidence: number;
  section?: string;
  rack?: string;
  aisle?: string;
  product_category?: string;
  brand?: string;
  arrangement_change_score?: number;
  status: string;
  title: string;
  description: string;
  recommended_action: string;
  resolution_note: string;
  frame_image_path: string | null;
  annotated_image_path: string | null;
  is_demo_data: boolean;
  detected_at: string;
  resolved_at: string | null;
}
