import '@testing-library/jest-dom/vitest';

// Polyfill ResizeObserver for Recharts ResponsiveContainer in jsdom
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}
(globalThis as any).ResizeObserver = ResizeObserverMock;

// Polyfill scrollIntoView for jsdom
Element.prototype.scrollIntoView = function () {};
