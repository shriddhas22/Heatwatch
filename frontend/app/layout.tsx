import type { Metadata } from 'next';
import 'leaflet/dist/leaflet.css';
import './globals.css';
import './drought-pages.css';

export const metadata: Metadata = {
  title: 'Maharashtra Drought Intelligence',
  description: 'Evidence-grounded agricultural drought intelligence for Maharashtra.',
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
