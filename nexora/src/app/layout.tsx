import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "NEXORA — A Company Built by a Community", template: "%s · NEXORA" },
  description: "Build your professional identity, contribute when opportunities arrive, and grow together in a community-driven company.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
