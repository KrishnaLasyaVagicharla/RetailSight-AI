import React from 'react';
import { ShelfMonitoringPage } from './ShelfMonitoringPage';
import { ShelfComparisonPage } from './ShelfComparisonPage';

export const ShelfOperationPage: React.FC = () => {
  return (
    <div className="space-y-12 scroll-smooth">
      <section id="shelf-monitoring">
        <ShelfMonitoringPage />
      </section>

      <div className="border-t border-slate-200 dark:border-[#253d57]" />

      <section id="shelf-comparison">
        <ShelfComparisonPage />
      </section>
    </div>
  );
};
