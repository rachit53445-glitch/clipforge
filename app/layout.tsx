import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "ClipForge AI — Turn long videos into shorts",
  description: "AI-assisted clipping, customizable captions and editing for creators."
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}