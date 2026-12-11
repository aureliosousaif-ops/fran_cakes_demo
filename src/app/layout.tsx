import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "FranCakes Demo",
  description: "Protótipo FranCakes em Next.js",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <body className="bg-[#FAF7F4] text-[#5B3A38] antialiased">{children}</body>
    </html>
  );
}
