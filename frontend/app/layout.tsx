import type { Metadata } from 'next';
import 'leaflet/dist/leaflet.css';
import './globals.css';
import './drought-pages.css';
import './dashboard.css';

export const metadata: Metadata = {
  title: 'Rainfall Anomaly Detection and Pattern Analysis | AI Prediction & Intelligence Platform',
  description: 'Autonomous rainfall anomaly detection, pattern analysis, short-horizon ML forecasting, and climate intelligence operations platform.',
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
