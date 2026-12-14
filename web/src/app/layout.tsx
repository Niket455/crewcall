import type { Metadata, Viewport } from "next";
import { Geist } from "next/font/google";

import { Providers } from "@/components/providers";
import { APP_NAME } from "@/lib/brand";
import "./globals.css";

const geistSans = Geist({ variable: "--font-sans", subsets: ["latin"] });

export const metadata: Metadata = {
  title: APP_NAME,
  description: "Plan events with your team: tasks, deadlines and reminders in one place.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} h-full antialiased`}>
      {/* 17px base: easier to read on a phone, outdoors, in a hurry. */}
      <body className="flex min-h-full flex-col text-[17px]">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
