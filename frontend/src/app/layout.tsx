import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "KariyerAI — Yapay Zekâ Destekli Kariyer Gelişim Platformu",
  description: "Gerçek iş vakaları, 0-5 rubrik bazlı AI değerlendirmesi ve oyunlaştırma platformu.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="tr">
      <body className="bg-slate-50 text-slate-900 antialiased">{children}</body>
    </html>
  );
}
