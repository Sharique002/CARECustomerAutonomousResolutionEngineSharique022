import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CARE — Customer Autonomous Resolution Engine",
  description:
    "An intelligent assistant that analyzes your request and makes the best decision for you. Fast, transparent, human-first customer support.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased">
        {/* Hero background image with living animations */}
        <div className="hero-bg" aria-hidden="true">
          <div className="hero-bg-image" />
          <div className="hero-bg-glow" />
          <div className="hero-bg-scanline" />
          <div className="hero-bg-vignette" />
        </div>
        <div className="ambient-bg" />
        <div className="relative z-10">{children}</div>
      </body>
    </html>
  );
}
