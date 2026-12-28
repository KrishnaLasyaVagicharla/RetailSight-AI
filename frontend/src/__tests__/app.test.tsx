import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ThemeProvider } from '../context/ThemeContext';
import { LanguageProvider } from '../context/LanguageContext';
import { AuthProvider } from '../context/AuthContext';
import { DashboardLayout } from '../layouts/DashboardLayout';
import { LoginPage } from '../pages/LoginPage';
import { ShelfOperationPage } from '../pages/ShelfOperationPage';
import { QualityPricingPage } from '../pages/QualityPricingPage';
import { AnalyticsReportsPage } from '../pages/AnalyticsReportsPage';
import { DashboardPage } from '../pages/DashboardPage';
import { CCTVMonitoringPage } from '../pages/CCTVMonitoringPage';
import { InventoryPage } from '../pages/InventoryPage';
import { ProductRecognitionPage } from '../pages/ProductRecognitionPage';
import { RestockingPage } from '../pages/RestockingPage';
import { EmployeeTasksPage } from '../pages/EmployeeTasksPage';
import { SettingsPage } from '../pages/SettingsPage';
import { MarkdownRenderer } from '../components/MarkdownRenderer';
import { AssistantDrawer } from '../components/AssistantDrawer';
import { findMatchingVoice, formatAssistantTextForCopy } from '../utils/assistantUtils';

function makeFetchMock() {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const json = (data: any, status = 200) =>
      new Response(JSON.stringify(data), {
        status,
        headers: { 'Content-Type': 'application/json' },
      });

    if (url.includes('/api/auth/setup-status')) return json({ needs_setup: false, user_count: 3 });
    if (url.includes('/api/auth/me')) {
      return json({
        id: 1,
        email: 'admin@retailsight.ai',
        full_name: 'Ananya Rao (Admin)',
        role: 'admin',
        store_id: 1,
        preferred_language: 'en',
        is_active: true,
        created_at: '2026-12-01T00:00:00Z',
      });
    }
    if (url.includes('/api/cctv/overview')) {
      return json({
        demo_mode: true,
        demo_label: 'DEMO MODE – Simulated CCTV Feeds',
        role: 'admin',
        summary: {
          total_cameras: 4,
          online_cameras: 3,
          offline_cameras: 1,
          active_alerts: 3,
          shelves_requiring_attention: 2,
          recently_detected_issues: 5,
        },
        cameras: [
          {
            id: 1,
            store_id: 1,
            store_name: 'RetailSight Flagship Mart',
            shelf_id: 1,
            shelf_name: 'Snacks & Biscuits Bay',
            camera_code: 'CAM-01',
            name: 'Camera 01 – Snacks Section',
            section: 'Snacks',
            location: 'Aisle 1 • Snacks & Biscuits Bay',
            preview_image_url: '/images/product_chips.jpg',
            is_online: true,
            monitoring_enabled: true,
            monitoring_status: 'Attention Required',
            active_alerts_count: 1,
            latest_issue: null,
            last_activity_at: '2026-12-25T06:00:00Z',
            is_demo_data: true,
          },
          {
            id: 4,
            store_id: 1,
            store_name: 'RetailSight Flagship Mart',
            shelf_id: 3,
            shelf_name: 'Personal Care Rack',
            camera_code: 'CAM-04',
            name: 'Camera 04 – Cosmetics Section',
            section: 'Cosmetics',
            location: 'Aisle 3 • Cosmetics & Personal Care',
            preview_image_url: '/images/shelf_cosmetics.jpg',
            is_online: false,
            monitoring_enabled: false,
            monitoring_status: 'Offline',
            active_alerts_count: 0,
            latest_issue: null,
            last_activity_at: '2026-12-25T03:00:00Z',
            is_demo_data: true,
          },
        ],
        events: [
          {
            id: 1,
            camera_id: 1,
            camera_code: 'CAM-01',
            camera_name: 'Camera 01 – Snacks Section',
            section: 'Snacks',
            shelf_location: 'Aisle 1 • Snacks & Biscuits Bay',
            store_id: 1,
            shelf_id: 1,
            shelf_name: 'Snacks & Biscuits Bay',
            assigned_to_id: null,
            assigned_to_name: null,
            assigned_task_id: null,
            assigned_task_status: null,
            issue_type: 'low_stock',
            severity: 'high',
            status: 'pending',
            title: 'Low stock detected in chips rack',
            description: 'Simulated check flagged reduced front-row facings.',
            recommended_action: 'Restock 12+ packs on Aisle 1.',
            resolution_note: '',
            confidence_label: 'Simulated Demo Event',
            overlay: [{ label: 'LOW STOCK', x: 42, y: 32, w: 22, h: 20, color: 'amber' }],
            related_modules: [{ label: 'Inventory Management', path: '/inventory' }],
            is_demo_data: true,
            detected_at: '2026-12-25T06:00:00Z',
            resolved_at: null,
          },
        ],
        employees: [{ id: 2, full_name: 'Ravi Kumar (Staff)', role: 'employee', email: 'employee@retailsight.ai' }],
      });
    }
    if (url.includes('/api/real-cctv/cameras')) {
      return json([
        {
          id: 1,
          name: 'Aisle 1 Overhead RTSP',
          location: 'Main Hall • Aisle 1',
          rtsp_url: 'rtsp://***:***@192.168.1.50:554/stream1',
          has_credentials: true,
          store_id: 1,
          store_name: 'RetailSight Flagship Mart',
          shelf_id: 1,
          shelf_name: 'Snacks & Biscuits Bay',
          frame_interval_sec: 30,
          confidence_threshold: 0.55,
          is_enabled: true,
          connection_status: 'disconnected',
          worker_running: false,
          last_frame_at: null,
          last_analysis_at: null,
          last_error: '',
          reconnect_attempts: 0,
          is_demo_data: false,
          created_at: '2026-12-26T00:00:00Z',
        },
      ]);
    }
    if (url.includes('/api/real-cctv/events')) return json([]);
    if (url.includes('/api/notifications/unread-count')) {
      return json({ unread_count: 1 });
    }
    if (url.includes('/api/notifications/mark-all-read')) {
      return json({ marked_read: 1, unread_count: 0 });
    }
    if (url.match(/\/api\/notifications\/\d+\/read/)) {
      return json({ item: { id: 1, is_read: true }, unread_count: 0 });
    }
    if (url.includes('/api/notifications')) {
      return json({
        unread_count: 1,
        total_count: 1,
        items: [
          {
            id: 1,
            recipient_user_id: 1,
            recipient_role: 'admin',
            notification_type: 'cctv_issue',
            cctv_event_id: 1,
            task_id: null,
            camera_name: 'Camera 01 – Snacks Section',
            shelf_location: 'Aisle 1 • Snacks & Biscuits Bay',
            issue_type: 'low_stock',
            issue_label: 'Low Stock Detected',
            severity: 'high',
            title: 'Low Stock Detected • CAM-01',
            description: 'Simulated check flagged reduced front-row facings.',
            recommended_action: 'Restock 12+ packs on Aisle 1.',
            link_path: '/cctv-monitoring?event=1',
            is_read: false,
            read_at: null,
            is_demo_data: true,
            created_at: '2026-12-25T06:00:00Z',
          },
        ],
      });
    }
    if (url.includes('/api/alerts')) {
      return json([
        {
          id: 1,
          alert_type: 'empty_shelf',
          severity: 'critical',
          status: 'pending',
          title: 'Milk packets out of stock on A2-DRY',
          description: 'Visible qty 0',
          shelf_name: 'Dairy & Beverages Cooler',
          is_demo_data: true,
          created_at: '2026-12-23T06:00:00Z',
        },
      ]);
    }
    if (url.includes('/api/dashboard/user-activity')) {
      return json({
        total_registered_users: 5,
        currently_active_users: 2,
        total_successful_logins: 14,
        peak_concurrent_users: 3,
        inactivity_window_minutes: 5,
        recent_logins: [
          {
            user_id: 1,
            full_name: 'Ananya Rao (Admin)',
            role: 'admin',
            last_login_at: '2026-12-28T05:30:00Z',
            last_seen_at: '2026-12-28T05:31:00Z',
            is_currently_active: true,
          },
        ],
      });
    }
    if (url.includes('/api/dashboard')) {
      return json({
        summary: {
          total_products: 12,
          total_products_detected: 36,
          total_inspections: 3,
          low_stock_count: 5,
          out_of_stock_count: 1,
          empty_shelves_count: 1,
          near_expiry_count: 3,
          pending_alerts_count: 5,
          price_mismatch_count: 2,
        },
        daily_detection_trend: [{ date: '2026-12-22', detected: 14, empty_spaces: 1, inspections: 1 }],
        condition_distribution: [
          { name: 'Good', value: 1 },
          { name: 'Needs Attention', value: 2 },
          { name: 'Critical', value: 1 },
        ],
        category_availability: [{ category: 'Biscuits', registered: 78, visible: 25, low_items: 1 }],
        recent_inspections: [
          {
            id: 2,
            shelf_name: 'Snacks & Biscuits Bay',
            condition_status: 'Needs Attention',
            total_detected: 12,
            empty_spaces_count: 2,
            is_demo_data: true,
            annotated_image_path: '/uploads/annotated/demo_snacks_after_ann.png',
            created_at: '2026-12-23T05:00:00Z',
          },
        ],
        recent_alerts: [],
        top_restocking: [],
        recent_activities: [],
        ai_engines: {
          detector: { active_engine: 'opencv_fallback' },
          ocr: { active_engine: 'unavailable' },
          vlm: { active_provider: 'local', mode_label: 'Local Grounded Demo Mode' },
        },
        live_user_activity: {
          total_registered_users: 5,
          currently_active_users: 2,
          total_successful_logins: 14,
          peak_concurrent_users: 3,
          inactivity_window_minutes: 5,
          recent_logins: [
            {
              user_id: 1,
              full_name: 'Ananya Rao (Admin)',
              role: 'admin',
              last_login_at: '2026-12-28T05:30:00Z',
              last_seen_at: '2026-12-28T05:31:00Z',
              is_currently_active: true,
            },
          ],
        },
      });
    }
    if (url.includes('/api/monitoring/engines')) {
      return json({
        detector: { active_engine: 'opencv_fallback', note: 'OpenCV fallback active.' },
        ocr: { active_engine: 'unavailable', setup_hint: 'Install EasyOCR' },
      });
    }
    if (url.includes('/api/monitoring/inspections')) {
      return json([
        {
          id: 1,
          store_id: 1,
          store_name: 'RetailSight Flagship Mart',
          shelf_id: 1,
          shelf_name: 'Snacks & Biscuits Bay',
          shelf_code: 'A1-SNK',
          source_type: 'demo',
          original_image_path: '/uploads/demo/demo_snacks_before.png',
          annotated_image_path: '/uploads/annotated/demo_snacks_before_ann.png',
          condition_status: 'Good',
          total_detected: 14,
          empty_spaces_count: 1,
          partial_empty_count: 0,
          misplaced_count: 0,
          coverage_ratio: 0.93,
          detection_engine: 'demo_fixture',
          ocr_engine: 'unavailable',
          is_demo_data: true,
          summary: 'Baseline',
          recommendations: [],
          processing_time_ms: 120,
          created_at: '2026-12-22T05:00:00Z',
        },
        {
          id: 2,
          store_id: 1,
          store_name: 'RetailSight Flagship Mart',
          shelf_id: 1,
          shelf_name: 'Snacks & Biscuits Bay',
          shelf_code: 'A1-SNK',
          source_type: 'demo',
          original_image_path: '/uploads/demo/demo_snacks_after.png',
          annotated_image_path: '/uploads/annotated/demo_snacks_after_ann.png',
          condition_status: 'Needs Attention',
          total_detected: 12,
          empty_spaces_count: 3,
          partial_empty_count: 1,
          misplaced_count: 1,
          coverage_ratio: 0.8,
          detection_engine: 'demo_fixture',
          ocr_engine: 'unavailable',
          is_demo_data: true,
          summary: 'After',
          recommendations: [],
          processing_time_ms: 140,
          created_at: '2026-12-23T05:00:00Z',
        },
      ]);
    }
    if (url.includes('/api/comparisons')) {
      return json([
        {
          id: 4,
          shelf_name: 'Snacks & Biscuits Bay',
          before_inspection_id: 1,
          after_inspection_id: 2,
          before_image_path: '/uploads/demo/demo_snacks_before.png',
          after_image_path: '/uploads/demo/demo_snacks_after.png',
          diff_image_path: '/uploads/comparisons/diff_feae3ff199.jpg',
          before_count: 14,
          after_count: 12,
          count_delta: -2,
          change_score: 7.68,
          condition_change: 'Good -> Needs Attention',
          changes: [{ zone: 'Middle-Center', area_pct: 3.2 }],
          ai_summary: 'Visual comparison complete.',
          created_at: '2026-12-23T06:00:00Z',
        },
      ]);
    }
    if (url.includes('/api/monitoring/detections')) {
      return json([
        {
          id: 1,
          inspection_id: 2,
          shelf_name: 'Snacks & Biscuits Bay',
          is_demo_data: true,
          product_id: 1,
          product_name: 'Parle-G Gold Biscuits 200g',
          product_sku: 'RS-BIS-001',
          detected_label: 'Parle-G Gold Biscuits 200g',
          detected_category: 'Biscuits',
          detected_brand: 'Parle',
          ocr_text: '',
          confidence: 0.92,
          zone: 'Top-Left',
          is_misplaced: false,
          is_damaged: false,
          is_verified: true,
          crop_image_path: null,
          created_at: '2026-12-23T05:00:00Z',
        },
      ]);
    }
    if (url.includes('/api/stores/shelves')) return json([{ id: 1, store_id: 1, name: 'Snacks & Biscuits Bay', code: 'A1-SNK', aisle: 'Aisle 1', section: 'Snacks', capacity: 30, condition_status: 'Needs Attention', created_at: '2026-12-23T00:00:00Z' }]);
    if (url.includes('/api/stores')) return json([{ id: 1, name: 'RetailSight Flagship Mart', code: 'HYD-01', address: 'Road 36', city: 'Hyderabad', manager_name: 'Ananya', is_active: true, shelf_count: 3, employee_count: 2, created_at: '2026-12-23T00:00:00Z' }]);
    if (url.includes('/api/products/categories')) return json(['Biscuits', 'Dairy']);
    if (url.includes('/api/products')) return json([{ id: 1, sku: 'RS-BIS-001', barcode: '8901063010012', name: 'Parle-G Gold Biscuits 200g', brand: 'Parle', category: 'Biscuits', description: '', price: 25, unit: 'pack', min_stock_threshold: 12, is_active: true }]);
    if (url.includes('/api/inventory')) return json([{ id: 1, store_id: 1, store_name: 'RetailSight Flagship Mart', shelf_id: 1, shelf_name: 'Snacks & Biscuits Bay', shelf_code: 'A1-SNK', product_id: 1, product_name: 'Parle-G Gold Biscuits 200g', sku: 'RS-BIS-001', barcode: '8901063010012', brand: 'Parle', category: 'Biscuits', price: 25, unit: 'pack', registered_quantity: 42, estimated_visible_quantity: 7, min_stock_threshold: 12, availability_status: 'Low Stock', last_verified_at: null, updated_at: '2026-12-23T00:00:00Z' }]);
    if (url.includes('/api/expiry')) return json([]);
    if (url.includes('/api/pricing')) return json([]);
    if (url.includes('/api/restocking')) return json([]);
    if (url.includes('/api/tasks')) return json([]);
    if (url.includes('/api/analytics')) return json({ summary: {}, daily_detection_trend: [], condition_distribution: [], category_availability: [], frequently_unavailable: [], store_comparison: [], restock_forecasts: [], restocking_status: [] });
    if (url.includes('/api/reports')) return json([]);
    if (url.includes('/api/users')) return json([]);
    if (url.includes('/api/auth/change-password')) {
      return json({
        status: 'ok',
        message: 'Password changed successfully. Please sign in again with your new password.',
      });
    }
    if (url.includes('/api/settings')) return json({ values: {}, ai_status: { detector: { active_engine: 'opencv_fallback', note: 'OK' }, ocr: { active_engine: 'unavailable' }, vlm: { active_provider: 'local', mode_label: 'Local Grounded Demo Mode' } } });
    if (url.includes('/api/assistant/status')) return json({ active_provider: 'local', mode_label: 'Local Grounded Demo Mode' });
    if (url.includes('/api/assistant/history')) return json([]);
    if (url.includes('/api/assistant/chat')) {
      return json({
        session_id: 's1',
        assistant_message: { id: 99, role: 'assistant', message: 'Parle-G Gold Biscuits needs restocking.', mode: 'local_grounded', sources: [] },
      });
    }
    return json({});
  });
}

const Providers: React.FC<{ children: React.ReactNode; initialEntries?: string[] }> = ({ children, initialEntries = ['/'] }) => (
  <ThemeProvider>
    <LanguageProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={initialEntries}>{children}</MemoryRouter>
      </AuthProvider>
    </LanguageProvider>
  </ThemeProvider>
);

describe('RetailSight AI Frontend UI QA', () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('rs_token', 'test-jwt-token');
    globalThis.fetch = makeFetchMock() as any;
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('LoginPage: toggles password visibility with eye icon and fills demo credentials', async () => {
    localStorage.removeItem('rs_token');
    render(
      <Providers initialEntries={['/login']}>
        <LoginPage />
      </Providers>
    );

    const pwInput = screen.getByPlaceholderText('••••••••') as HTMLInputElement;
    expect(pwInput.type).toBe('password');

    const toggleBtn = screen.getByRole('button', { name: /show password/i });
    fireEvent.click(toggleBtn);
    expect(pwInput.type).toBe('text');

    fireEvent.click(screen.getByRole('button', { name: /hide password/i }));
    expect(pwInput.type).toBe('password');

    fireEvent.click(screen.getByText('Admin'));
    expect((screen.getByPlaceholderText('name@retailsight.ai') as HTMLInputElement).value).toBe('admin@retailsight.ai');
  });

  it('DashboardLayout: renders flat sidebar items including CCTV Monitoring (no dropdowns) and working header controls', async () => {
    render(
      <Providers initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<DashboardLayout />}>
            <Route index element={<DashboardPage />} />
          </Route>
        </Routes>
      </Providers>
    );

    await waitFor(() => expect(screen.getByText('Dashboard Overview')).toBeInTheDocument());

    const nav = document.querySelector('aside nav');
    expect(nav).not.toBeNull();
    const links = Array.from(nav!.querySelectorAll('a'));
    expect(links.map((a) => a.textContent?.trim())).toEqual([
      'Dashboard',
      'Shelf Operation',
      'CCTV Monitoring',
      'Product Recognition',
      'Inventory Management',
      'Restocking',
      'Quality & Pricing',
      'Employee Tasks',
      'Analytics & Reports',
      'Settings',
    ]);

    // Theme toggle persists to localStorage and sets .dark on <html>
    const themeBtn = screen.getByRole('button', { name: /switch to dark mode/i });
    fireEvent.click(themeBtn);
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(localStorage.getItem('rs_theme')).toBe('dark');

    // Language switcher switches UI to Telugu & persists
    fireEvent.click(screen.getByRole('button', { name: /select language/i }));
    fireEvent.click(screen.getByText('తెలుగు'));
    expect(localStorage.getItem('rs_language')).toBe('te');
    await waitFor(() => expect(screen.getByText('డాష్‌బోర్డ్ సారాంశం')).toBeInTheDocument());

    // Switch back to English
    fireEvent.click(screen.getByRole('button', { name: /భాషను ఎంచుకోండి/i }));
    fireEvent.click(screen.getAllByText('English')[0]);
    expect(localStorage.getItem('rs_language')).toBe('en');

    // Separate Alerts link points to /alerts with unresolved badge
    const alertsLink = screen.getByRole('link', { name: /open alerts & notifications page/i });
    expect(alertsLink.getAttribute('href')).toBe('/alerts');
    expect(alertsLink.textContent).toContain('1');

    // Notifications bell popover opens with unread CCTV notification AND preserved store alert
    expect(screen.getByTestId('notif-unread-badge').textContent).toBe('1');
    fireEvent.click(screen.getByRole('button', { name: /^notifications$/i }));
    await waitFor(() => expect(screen.getByText('Low Stock Detected • CAM-01')).toBeInTheDocument());
    expect(screen.getByText('Milk packets out of stock on A2-DRY')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /mark all read/i }));
    await waitFor(() => expect(screen.queryByTestId('notif-unread-badge')).not.toBeInTheDocument());

    // Ask Assistant button opens right-side drawer and sends a message
    fireEvent.click(screen.getByRole('button', { name: /open retailsight ai assistant/i }));
    await waitFor(() => expect(screen.getByRole('dialog', { name: /retailsight assistant/i })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /which products need restocking/i }));
    await waitFor(() => expect(screen.getByText('Parle-G Gold Biscuits needs restocking.')).toBeInTheDocument());
  });

  it('ShelfOperationPage: renders Shelf Monitoring above Shelf Comparison and displays real Highlighted Diff Overlay', async () => {
    render(
      <Providers initialEntries={['/shelf-operation']}>
        <ShelfOperationPage />
      </Providers>
    );

    await waitFor(() => expect(screen.getByText('Historical Shelf Comparison')).toBeInTheDocument());

    const monSection = document.getElementById('shelf-monitoring');
    const compSection = document.getElementById('shelf-comparison');
    expect(monSection).not.toBeNull();
    expect(compSection).not.toBeNull();
    // Shelf Monitoring precedes Shelf Comparison in DOM order
    expect(monSection!.compareDocumentPosition(compSection!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    const diffImg = screen.getByAltText('Highlighted difference overlay') as HTMLImageElement;
    expect(diffImg.getAttribute('src')).toBe('/uploads/comparisons/diff_feae3ff199.jpg');
  });

  it('QualityPricingPage: renders Expiry Monitoring above Price Verification', async () => {
    render(
      <Providers initialEntries={['/quality-pricing']}>
        <QualityPricingPage />
      </Providers>
    );

    await waitFor(() => expect(screen.getByText('Price Verification & Label Check')).toBeInTheDocument());
    const expSec = document.getElementById('expiry-monitoring');
    const prSec = document.getElementById('price-verification');
    expect(expSec!.compareDocumentPosition(prSec!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('AnalyticsReportsPage: renders Analytics above Reports', async () => {
    render(
      <Providers initialEntries={['/analytics-reports']}>
        <AnalyticsReportsPage />
      </Providers>
    );

    await waitFor(() => expect(screen.getByText('Automated PDF Reports')).toBeInTheDocument());
    const anSec = document.getElementById('analytics');
    const repSec = document.getElementById('reports');
    expect(anSec!.compareDocumentPosition(repSec!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('Individual pages render cleanly: ProductRecognition, Inventory, Restocking, Tasks, Settings', async () => {
    const { rerender } = render(
      <Providers>
        <ProductRecognitionPage />
      </Providers>
    );
    await waitFor(() => expect(screen.getAllByText('Parle-G Gold Biscuits 200g').length).toBeGreaterThanOrEqual(1));

    rerender(
      <Providers>
        <InventoryPage />
      </Providers>
    );
    await waitFor(() => expect(screen.getByText('Inventory Management')).toBeInTheDocument());

    rerender(
      <Providers>
        <RestockingPage />
      </Providers>
    );
    await waitFor(() => expect(screen.getByText('Smart Restocking Recommendations')).toBeInTheDocument());

    rerender(
      <Providers>
        <EmployeeTasksPage />
      </Providers>
    );
    await waitFor(() => expect(screen.getByText('Employee Tasks')).toBeInTheDocument());

    rerender(
      <Providers>
        <SettingsPage />
      </Providers>
    );
    await waitFor(() => expect(screen.getByText('Store Management')).toBeInTheDocument());
  });

  it('CCTVMonitoringPage: renders Demo Mode banner, camera cards, alerts, and camera detail modal', async () => {
    render(
      <Providers initialEntries={['/cctv-monitoring']}>
        <CCTVMonitoringPage />
      </Providers>
    );

    await waitFor(() => expect(screen.getByText('DEMO MODE – Simulated CCTV Feeds')).toBeInTheDocument());
    expect(screen.getAllByText('Camera 01 – Snacks Section').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Camera 04 – Cosmetics Section')).toBeInTheDocument();
    expect(screen.getByText('Camera Offline (Simulated)')).toBeInTheDocument();
    expect(screen.getByText('Low stock detected in chips rack')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /simulate event/i })).toBeInTheDocument();

    // Open Camera detail modal
    fireEvent.click(screen.getAllByRole('button', { name: /view camera/i })[0]);
    await waitFor(() => expect(screen.getByText('DEMO MODE – Simulated Overlay')).toBeInTheDocument());

    // Switch to Real IP Cameras (RTSP) tab — strictly separated from Demo Mode
    fireEvent.click(screen.getByRole('button', { name: /real ip cameras \(rtsp\)/i }));
    await waitFor(() => expect(screen.getByText('Aisle 1 Overhead RTSP')).toBeInTheDocument());
    expect(screen.getByText(/Encrypted \(stored\)/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /add rtsp camera/i })).toBeInTheDocument();
  });

  it('ProductRecognitionPage: renders Automatic Photo & Video Upload panel without requiring manual product names', async () => {
    render(
      <Providers initialEntries={['/recognition']}>
        <ProductRecognitionPage />
      </Providers>
    );

    await waitFor(() => expect(screen.getByText('Automatic Photo & Video Shelf Recognition')).toBeInTheDocument());
    expect(screen.getByText(/Upload Shelf Photo \(Auto-Detect\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Upload Shelf Video \(Multi-Frame\)/i)).toBeInTheDocument();
  });

  it('SettingsPage: Change Password validates mismatch, submits, clears token, and redirects to login with success notice', async () => {
    render(
      <Providers initialEntries={['/settings']}>
        <Routes>
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </Providers>
    );

    await waitFor(() => expect(screen.getByText('Change Password')).toBeInTheDocument());

    const cur = screen.getByLabelText(/^current password$/i);
    const np = screen.getByLabelText(/^new password$/i);
    const cnp = screen.getByLabelText(/^confirm new password$/i);

    // Mismatch shows validation error without logging out
    fireEvent.change(cur, { target: { value: 'OldPass@1' } });
    fireEvent.change(np, { target: { value: 'NewStrong@2027' } });
    fireEvent.change(cnp, { target: { value: 'Mismatch@2027' } });
    fireEvent.click(screen.getByRole('button', { name: /update password/i }));
    await waitFor(() => expect(screen.getByText(/do not match/i)).toBeInTheDocument());
    expect(localStorage.getItem('rs_token')).toBe('test-jwt-token');

    // Valid strong matching password submits, clears token, redirects to /login with notice
    fireEvent.change(cnp, { target: { value: 'NewStrong@2027' } });
    fireEvent.click(screen.getByRole('button', { name: /update password/i }));
    await waitFor(() =>
      expect(screen.getByText(/Password changed successfully\. Please sign in again/i)).toBeInTheDocument()
    );
    expect(localStorage.getItem('rs_token')).toBeNull();
  });
});

describe('AI Assistant Markdown & Metadata Filtering', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('MarkdownRenderer formats headings, bold text, responsive tables, lists, multilingual text, and full final paragraph', () => {
    const sampleMd = [
      '## Urgent Inventory Summary',
      '',
      '**Priority Items** requiring immediate attention:',
      '',
      '| Product | Visible Qty | Status |',
      '| --- | :---: | --- |',
      '| **Parle-G Gold** | 2 | Low Stock |',
      '| Amul Milk 500ml | 0 | Out of Stock |',
      '',
      '### Action Steps',
      '1. Restock **Amul Milk 500ml** immediately.',
      '2. Verify shelf A1-SNK spacing.',
      '',
      '- తెలుగు: పాల ప్యాకెట్లు వెంటనే రీస్టాక్ చేయండి.',
      '- हिन्दी: दूध के पैकेट तुरंत रीस्टॉक करें।',
      '',
      'Final recommendation paragraph: Prioritize Dairy Cooler first and re-inspect within 2 hours.',
    ].join('\n');

    const { container } = render(<MarkdownRenderer content={sampleMd} />);

    // Headings
    expect(screen.getByRole('heading', { level: 2, name: 'Urgent Inventory Summary' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'Action Steps' })).toBeInTheDocument();

    // Bold text rendered as <strong>, no raw ** or |
    const strongEls = container.querySelectorAll('strong');
    expect(Array.from(strongEls).some((el) => el.textContent === 'Priority Items')).toBe(true);
    expect(Array.from(strongEls).some((el) => el.textContent === 'Parle-G Gold')).toBe(true);
    expect(container.textContent).not.toContain('**');

    // Responsive table wrapper & cells
    const table = container.querySelector('table');
    expect(table).not.toBeNull();
    expect(table!.parentElement?.className).toContain('overflow-x-auto');
    expect(screen.getAllByText('Amul Milk 500ml').length).toBe(2);

    // Ordered & unordered lists + Telugu/Hindi
    expect(container.querySelectorAll('ol li').length).toBe(2);
    expect(container.querySelectorAll('ul li').length).toBe(2);
    expect(screen.getByText(/తెలుగు:/)).toBeInTheDocument();
    expect(screen.getByText(/हिन्दी:/)).toBeInTheDocument();

    // Final paragraph preserved completely
    expect(
      screen.getByText('Final recommendation paragraph: Prioritize Dairy Cooler first and re-inspect within 2 hours.')
    ).toBeInTheDocument();
  });

  it('AssistantDrawer hides groq_rag, local_grounded_fallback, and RAG retrieval score badges', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const json = (data: any) =>
          new Response(JSON.stringify(data), { status: 200, headers: { 'Content-Type': 'application/json' } });

        if (url.includes('/api/assistant/status')) {
          return json({ active_provider: 'groq', mode_label: 'Groq RAG (llama-3.3-70b-versatile)' });
        }
        if (url.includes('/api/monitoring/inspections')) {
          return json([{ id: 2, shelf_name: 'Snacks & Biscuits Bay' }]);
        }
        if (url.includes('/api/assistant/history')) {
          return json([
            {
              id: 10,
              session_id: 'sess_test1',
              role: 'assistant',
              message:
                '[Groq API unavailable: timeout. Falling back to Local Grounded Mode.]\n\n### Restock List\n\n| Item | Qty |\n| --- | --- |\n| **Lays Classic** | 1 |',
              mode: 'local_grounded_fallback',
              sources: [
                { type: 'summary', label: 'Products: 12 | Low Stock: 5' },
                { type: 'rag', label: 'RAG: Product — Lays Classic (0.8421)' },
                { type: 'inspection', label: 'Inspection #2 (Snacks & Biscuits Bay)' },
              ],
            },
          ]);
        }
        return json({});
      })
    );

    render(
      <MemoryRouter>
        <ThemeProvider>
          <LanguageProvider>
            <AssistantDrawer open={true} onClose={() => {}} />
          </LanguageProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByRole('heading', { level: 3, name: 'Restock List' })).toBeInTheDocument());
    expect(screen.getByText('Lays Classic')).toBeInTheDocument();
    expect(screen.getByText('Products: 12 | Low Stock: 5')).toBeInTheDocument();
    expect(screen.getByText('Inspection #2 (Snacks & Biscuits Bay)')).toBeInTheDocument();

    // Technical metadata must be hidden
    expect(screen.queryByText(/groq_rag/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/local_grounded_fallback/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/RAG: Product/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/llama-3\.3-70b-versatile/i)).not.toBeInTheDocument();
  });

  it('formatAssistantTextForCopy strips internal metadata and formats tables & lists cleanly', () => {
    const raw = [
      '[Groq API unavailable: timeout. Falling back to Local Grounded Mode.]',
      '## Restock Summary',
      '| Product | Qty |',
      '| --- | --- |',
      '| **Parle-G** | 3 |',
      '- Check Aisle 1',
      'groq_rag',
    ].join('\n');

    const copied = formatAssistantTextForCopy(raw);
    expect(copied).toContain('Restock Summary');
    expect(copied).toContain('Product\tQty');
    expect(copied).toContain('Parle-G\t3');
    expect(copied).toContain('• Check Aisle 1');
    expect(copied).not.toContain('groq_rag');
    expect(copied).not.toContain('Groq API unavailable');
    expect(copied).not.toContain('**');
    expect(copied).not.toContain('| ---');
  });

  it('findMatchingVoice matches exact language and never silently falls back from Telugu to English', () => {
    const englishOnlyVoices = [
      { lang: 'en-US', name: 'US English' } as SpeechSynthesisVoice,
      { lang: 'en-IN', name: 'India English' } as SpeechSynthesisVoice,
    ];
    expect(findMatchingVoice('en-IN', englishOnlyVoices)?.lang).toBe('en-IN');
    expect(findMatchingVoice('te-IN', englishOnlyVoices)).toBeNull();
    expect(findMatchingVoice('hi-IN', englishOnlyVoices)).toBeNull();

    const withTelugu = [...englishOnlyVoices, { lang: 'te-IN', name: 'Telugu India' } as SpeechSynthesisVoice];
    expect(findMatchingVoice('te-IN', withTelugu)?.lang).toBe('te-IN');
  });

  it('AssistantDrawer: supports Speak/Stop Speaking, Feedback, Copy, missing Telugu voice notice, Edit, and Delete modal', async () => {
    const speakMock = vi.fn();
    const cancelMock = vi.fn();
    Object.defineProperty(window, 'speechSynthesis', {
      configurable: true,
      value: {
        speak: speakMock,
        cancel: cancelMock,
        getVoices: () => [{ lang: 'en-IN', name: 'India English' }],
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      },
    });
    (globalThis as any).SpeechSynthesisUtterance = class {
      text: string;
      lang = '';
      voice: any = null;
      onend: any = null;
      onerror: any = null;
      constructor(text: string) { this.text = text; }
    };
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText: writeTextMock },
    });

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const json = (data: any) =>
          new Response(JSON.stringify(data), { status: 200, headers: { 'Content-Type': 'application/json' } });

        if (url.includes('/api/assistant/status')) return json({ active_provider: 'groq', mode_label: 'Groq RAG' });
        if (url.includes('/api/monitoring/inspections')) return json([]);
        if (url.includes('/api/assistant/history')) {
          return json([
            { id: 1, session_id: 's_ui', role: 'user', message: 'Check snacks stock' },
            { id: 2, session_id: 's_ui', role: 'assistant', message: 'Parle-G has 7 visible units.', sources: [], feedback: null },
          ]);
        }
        if (url.includes('/feedback')) return json({ message_id: 2, feedback: 'up' });
        if (url.includes('/edit')) {
          return json({
            session_id: 's_ui',
            edited_message: { id: 1, role: 'user', message: 'Check dairy stock' },
            removed_message_ids: [2],
            assistant_message: { id: 3, role: 'assistant', message: 'Milk is out of stock.', sources: [], feedback: null },
          });
        }
        if (url.includes('/api/assistant/messages/1') && init?.method === 'DELETE') {
          return json({ status: 'deleted', deleted_ids: [1, 3] });
        }
        return json({});
      })
    );

    render(
      <MemoryRouter>
        <ThemeProvider>
          <LanguageProvider>
            <AssistantDrawer open={true} onClose={() => {}} />
          </LanguageProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText('Parle-G has 7 visible units.')).toBeInTheDocument());

    // Speak -> Stop Speaking -> Speak again
    fireEvent.click(screen.getByRole('button', { name: /^speak$/i }));
    expect(speakMock).toHaveBeenCalledTimes(1);
    const stopBtn = screen.getByRole('button', { name: /stop speaking/i });
    fireEvent.click(stopBtn);
    expect(cancelMock).toHaveBeenCalled();
    expect(screen.getByRole('button', { name: /^speak$/i })).toBeInTheDocument();

    // Missing Telugu voice shows friendly warning instead of falling back to English
    fireEvent.change(screen.getByRole('combobox', { name: /select language/i }), { target: { value: 'te' } });
    await waitFor(() => expect(screen.getByRole('button', { name: /వినండి/i })).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /వినండి/i }));
    await waitFor(() => expect(screen.getByText(/Telugu \(te-IN\) speech voice is not available/i)).toBeInTheDocument());
    // Switch back to English
    fireEvent.change(screen.getByRole('combobox', { name: /భాషను ఎంచుకోండి/i }), { target: { value: 'en' } });

    // Copy button shows Copied!
    fireEvent.click(screen.getByRole('button', { name: /^copy$/i }));
    await waitFor(() => expect(writeTextMock).toHaveBeenCalledWith('Parle-G has 7 visible units.'));
    await waitFor(() => expect(screen.getByText('Copied!')).toBeInTheDocument());

    // Thumbs Up feedback toggles active state
    const likeBtn = screen.getByRole('button', { name: /^helpful$/i });
    fireEvent.click(likeBtn);
    await waitFor(() => expect(likeBtn.getAttribute('aria-pressed')).toBe('true'));

    // Edit user message -> Save -> regenerates response
    fireEvent.click(screen.getByRole('button', { name: /^edit$/i }));
    const editor = screen.getByPlaceholderText(/edit your message/i);
    fireEvent.change(editor, { target: { value: 'Check dairy stock' } });
    fireEvent.click(screen.getByRole('button', { name: /^save$/i }));
    await waitFor(() => expect(screen.getByText('Milk is out of stock.')).toBeInTheDocument());
    expect(screen.queryByText('Parle-G has 7 visible units.')).not.toBeInTheDocument();

    // Delete user message opens confirmation dialog and deletes pair
    fireEvent.click(screen.getAllByRole('button', { name: /^delete$/i })[0]);
    await waitFor(() => expect(screen.getByText('Delete Message')).toBeInTheDocument());
    const modalButtons = screen.getAllByRole('button', { name: /^delete$/i });
    fireEvent.click(modalButtons[modalButtons.length - 1]);
    await waitFor(() => expect(screen.queryByText('Check dairy stock')).not.toBeInTheDocument());
  });

  it('LoginPage: opens Forgot Password modal and shows honest SMTP configuration notice', async () => {
    localStorage.removeItem('rs_token');
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const json = (data: any) =>
          new Response(JSON.stringify(data), { status: 200, headers: { 'Content-Type': 'application/json' } });
        if (url.includes('/api/auth/setup-status')) return json({ needs_setup: false, user_count: 3 });
        if (url.includes('/api/auth/password-reset-status')) return json({ email_configured: false, expires_minutes: 15 });
        return json({});
      })
    );

    render(
      <Providers initialEntries={['/login']}>
        <LoginPage />
      </Providers>
    );

    fireEvent.click(screen.getByRole('button', { name: /forgot password\?/i }));
    await waitFor(() => expect(screen.getByText('Reset Your Password')).toBeInTheDocument());
    expect(screen.getByText('Email Delivery Not Configured')).toBeInTheDocument();
  });

  it('DashboardPage renders Admin Live User Activity section with stats and recent logins', async () => {
    localStorage.setItem('rs_token', 'mock-jwt');
    render(
      <Providers>
        <DashboardPage />
      </Providers>
    );

    await waitFor(() => expect(screen.getByText('Live User Activity')).toBeInTheDocument());
    expect(screen.getByText('Total Registered Users')).toBeInTheDocument();
    expect(screen.getByText('Currently Active Users')).toBeInTheDocument();
    expect(screen.getByText('Total Successful Logins')).toBeInTheDocument();
    expect(screen.getByText('Peak Concurrent Users')).toBeInTheDocument();
    expect(screen.getByText('Recent Login Activity')).toBeInTheDocument();
    expect(screen.getByText('Ananya Rao (Admin)')).toBeInTheDocument();
  });
});
