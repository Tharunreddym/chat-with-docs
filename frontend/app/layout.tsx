import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DocChat: ask your documents",
  description: "Upload PDF and Word files, ask questions and see the exact passage behind every answer.",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#0c0c16" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
