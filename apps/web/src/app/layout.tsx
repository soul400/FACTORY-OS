import type { Metadata } from "next";
import "./globals.css";
import { AuthGate } from "@/components/AuthGate";

export const metadata: Metadata = {
  title: "FACTORY OS — مصنع العقول الرقمية",
  description: "نظام تشغيل المصانع الذكية المحلي",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ar" dir="rtl">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased"><AuthGate>{children}</AuthGate></body>
    </html>
  );
}
