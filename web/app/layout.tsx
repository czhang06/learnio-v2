import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { IBM_Plex_Mono, Schibsted_Grotesk } from "next/font/google";
import { ViewTransitions } from "next-view-transitions";
import "./globals.css";
import WakeCurtain from "@/components/WakeCurtain";
import Providers from "@/lib/account";

// One family for the whole interface; headings use its heavy weights.
const ui = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-ui", display: "swap" });
// SQL and other code lifted from an exam.
const code = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-code", display: "swap" });

export const metadata: Metadata = {
  title: "LearnIO",
  description: "Build a question bank from past exams and generate practice exams.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#e4e7eb" },
    { media: "(prefers-color-scheme: dark)", color: "#121418" },
  ],
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    // Page changes cross-fade where the browser supports View Transitions.
    <ViewTransitions>
      <html lang="en" className={`${ui.variable} ${code.variable}`}>
        <body>
          <Providers>
            {children}
            <WakeCurtain />
          </Providers>
        </body>
      </html>
    </ViewTransitions>
  );
}
