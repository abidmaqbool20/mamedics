import type { Metadata } from "next";
import { BRAND } from "../../../lib/brand";

export const metadata: Metadata = {
  manifest: "/employee-app/manifest.webmanifest",
  appleWebApp: { capable: true, title: BRAND.short, statusBarStyle: "default" },
  icons: { apple: "/employee-app/apple-touch-icon.png" },
};

export default function EmployeeLayout({ children }: { children: React.ReactNode }) {
  return children;
}
