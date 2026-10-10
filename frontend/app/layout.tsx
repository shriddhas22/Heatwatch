import type { Metadata } from 'next';
import 'leaflet/dist/leaflet.css';
import './globals.css';

export const metadata: Metadata = {
  title: 'HeatWatch — Maharashtra Heat Monitoring and Visualization',
  description: 'Current and historical weather visualization across Maharashtra, India.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="bg-white dark:bg-heatwatch-navy text-gray-900 dark:text-gray-100">
        {children}
      </body>
    </html>
  );
}
