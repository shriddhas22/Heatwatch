import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'HeatWatch India - Heatwave Intelligence Platform',
  description: 'Heatwave monitoring, forecasting, and early warning system for India',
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
