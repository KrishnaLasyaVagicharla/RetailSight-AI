import React from 'react';
import { AnalyticsPage } from './AnalyticsPage';
import { ReportsPage } from './ReportsPage';

export const AnalyticsReportsPage: React.FC = () => {
  return (
    <div className="space-y-12 scroll-smooth">
      <section id="analytics">
        <AnalyticsPage />
      </section>

      <div className="border-t border-slate-200 dark:border-[#253d57]" />

      <section id="reports">
        <ReportsPage />
      </section>
    </div>
  );
};
