import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { DashboardLayout } from './layouts/DashboardLayout';
import { LoadingSpinner } from './components/UI';
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { CCTVMonitoringPage } from './pages/CCTVMonitoringPage';
import { ShelfMonitoringPage } from './pages/ShelfMonitoringPage';
import { ProductRecognitionPage } from './pages/ProductRecognitionPage';
import { InventoryPage } from './pages/InventoryPage';
import { ShelfComparisonPage } from './pages/ShelfComparisonPage';
import { AIAssistantPage } from './pages/AIAssistantPage';
import { RestockingPage } from './pages/RestockingPage';
import { ExpiryMonitoringPage } from './pages/ExpiryMonitoringPage';
import { PriceVerificationPage } from './pages/PriceVerificationPage';
import { AlertsPage } from './pages/AlertsPage';
import { EmployeeTasksPage } from './pages/EmployeeTasksPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { ReportsPage } from './pages/ReportsPage';
import { ShelfOperationPage } from './pages/ShelfOperationPage';
import { QualityPricingPage } from './pages/QualityPricingPage';
import { AnalyticsReportsPage } from './pages/AnalyticsReportsPage';
import { StoreManagementPage } from './pages/StoreManagementPage';
import { UserManagementPage } from './pages/UserManagementPage';
import { SettingsPage } from './pages/SettingsPage';

const ProtectedRoute: React.FC<{ children: React.ReactNode; adminOnly?: boolean }> = ({ children, adminOnly }) => {
  const { user, loading } = useAuth();
  if (loading) return <div className="min-h-screen flex items-center justify-center"><LoadingSpinner label="Starting RetailSight AI..." /></div>;
  if (!user) return <Navigate to="/login" replace />;
  if (adminOnly && user.role !== 'admin') return <Navigate to="/" replace />;
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <DashboardLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="cctv-monitoring" element={<CCTVMonitoringPage />} />
            <Route path="shelf-operation" element={<ShelfOperationPage />} />
            <Route path="monitoring" element={<ShelfMonitoringPage />} />
            <Route path="recognition" element={<ProductRecognitionPage />} />
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="comparison" element={<ShelfComparisonPage />} />
            <Route path="assistant" element={<AIAssistantPage />} />
            <Route path="restocking" element={<RestockingPage />} />
            <Route path="quality-pricing" element={<QualityPricingPage />} />
            <Route path="expiry" element={<ExpiryMonitoringPage />} />
            <Route path="pricing" element={<PriceVerificationPage />} />
            <Route path="alerts" element={<AlertsPage />} />
            <Route path="tasks" element={<EmployeeTasksPage />} />
            <Route path="analytics-reports" element={<AnalyticsReportsPage />} />
            <Route path="analytics" element={<AnalyticsPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="stores" element={<ProtectedRoute adminOnly><StoreManagementPage /></ProtectedRoute>} />
            <Route path="users" element={<ProtectedRoute adminOnly><UserManagementPage /></ProtectedRoute>} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
