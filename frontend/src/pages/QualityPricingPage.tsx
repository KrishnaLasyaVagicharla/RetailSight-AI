import React from 'react';
import { ExpiryMonitoringPage } from './ExpiryMonitoringPage';
import { PriceVerificationPage } from './PriceVerificationPage';

export const QualityPricingPage: React.FC = () => {
  return (
    <div className="space-y-12 scroll-smooth">
      <section id="expiry-monitoring">
        <ExpiryMonitoringPage />
      </section>

      <div className="border-t border-slate-200 dark:border-[#253d57]" />

      <section id="price-verification">
        <PriceVerificationPage />
      </section>
    </div>
  );
};
