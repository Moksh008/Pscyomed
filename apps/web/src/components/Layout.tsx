import React, { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { Header } from './Header';
import { Sidebar } from './Sidebar';
import { TourProvider, useTour } from './Tour';

export function Layout() {
  return (
    <TourProvider>
      <Shell />
    </TourProvider>
  );
}

function Shell() {
  const [open, setOpen] = useState(false);
  const tour = useTour();
  return (
    <div className="min-h-screen bg-[#0B0F19] text-gray-100 flex flex-col">
      <Header onToggleSidebar={() => setOpen((o) => !o)} />
      <div className="flex flex-1">
        {/* On small screens the sidebar is hidden; keep it open while the tour points at it. */}
        <Sidebar open={open || tour.active} onNavigate={() => setOpen(false)} />
        <main className="flex-1 min-w-0 p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
