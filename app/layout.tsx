import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  metadataBase: new URL('http://localhost:3000'),
  title: 'Écouter! — French listening studio',
  description: 'A word-synced French listening studio for podcasts, dictation, and video.',
  icons: {
    icon: [{ url: '/favicon.svg?v=3', type: 'image/svg+xml' }],
    shortcut: '/favicon.svg?v=3',
    apple: '/favicon.png?v=2',
  },
  openGraph: {
    title: 'Écouter! — French listening studio',
    description: 'French listening, made clear.',
    siteName: 'Écouter!',
    images: [{ url: '/og.png', width: 1200, height: 630 }],
  },
  twitter: {
    card: 'summary_large_image',
    title: 'Écouter! — French listening studio',
    description: 'French listening, made clear.',
    images: ['/og.png'],
  },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://www.youtube.com" />
        <link rel="preconnect" href="https://i.ytimg.com" />
      </head>
      <body>{children}</body>
    </html>
  );
}
