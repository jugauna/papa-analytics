import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Papa Analytics",
  description: "GIS local para análisis de papa — alternativa a PIX4Dfields",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
