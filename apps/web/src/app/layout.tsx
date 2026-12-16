import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "GraphGuard",
  description: "Evidence grounded cross repository change planning",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
