import './globals.css';
import MotionPrefs from '../components/MotionPrefs';

export const metadata = {
  title: 'EntangleBio — Molecular Discovery, Connected',
  description:
    'EntangleBio is a connected molecular discovery workspace for prediction, candidate design, docking, and evidence-led decisions.',
};

export const viewport = {
  themeColor: '#f3f5f7',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Geist:wght@300..700&family=Newsreader:ital,opsz,wght@0,6..72,300..500;1,6..72,300..500&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="bg-paper text-ink font-sans antialiased selection:bg-ink selection:text-paper">
        <MotionPrefs />
        {children}
      </body>
    </html>
  );
}
