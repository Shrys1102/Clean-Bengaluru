import React, { useState } from 'react';
import Navbar from '../components/layout/Navbar';
import Footer from '../components/layout/Footer';
import HeroSection from '../components/dashboard/HeroSection';
import StatsStrip from '../components/dashboard/StatsStrip';
import ShowcaseSection from '../components/dashboard/ShowcaseSection';
import ProgressSection from '../components/dashboard/ProgressSection';
import HowItWorksSection from '../components/dashboard/HowItWorksSection';
import CityPulseSection from '../components/dashboard/CityPulseSection';
import AboutSection from '../components/dashboard/AboutSection';
import PublicReportModal from '../components/reports/PublicReportModal';

export default function HomePage({ onOpenUserLogin, onOpenAdminLogin }) {
  const [isReportModalOpen, setIsReportModalOpen] = useState(false);

  return (
    <div className="app-shell">
      <Navbar onOpenUserLogin={onOpenUserLogin} />
      <main id="top">
        <HeroSection onOpenUserLogin={onOpenUserLogin} />
        <StatsStrip />
        <ShowcaseSection />
        <ProgressSection />
        <HowItWorksSection />
        <CityPulseSection />
        <AboutSection
          onOpenUserLogin={onOpenUserLogin}
          onOpenAdminLogin={onOpenAdminLogin}
        />
      </main>
      <Footer />
      <PublicReportModal
        isOpen={isReportModalOpen}
        onClose={() => setIsReportModalOpen(false)}
      />
    </div>
  );
}
