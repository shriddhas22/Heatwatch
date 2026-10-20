import type { Metadata } from 'next';
import 'leaflet/dist/leaflet.css';
import './globals.css';
import './drought-pages.css';
import './dashboard.css';

export const metadata: Metadata = {
  title: 'HeatWatch India | Climate & Heatwave Intelligence Command Center',
  description: 'Autonomous heatwave early-warning, AI anomaly detection, and climate intelligence operations platform.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        {children}
      </body>
    </html>
  );
}
