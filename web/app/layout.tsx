import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Twiggy Genie — AI Food Delivery",
  description: "Premium dark food delivery powered by FastMCP & Google ADK",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#101010] text-white antialiased">
        {children}
      </body>
    </html>
  );
}
