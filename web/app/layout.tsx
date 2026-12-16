import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Archivo, IBM_Plex_Mono } from "next/font/google";
import { ViewTransitions } from "next-view-transitions";
import "./globals.css";
import WakeCurtain from "@/components/WakeCurtain";
import Providers from "@/lib/account";

// Archivo, the face of printed forms: its width axis gives the condensed
// headings (font-stretch 62%) and the wide tracked labels (112-125%).
const ui = Archivo({
  subsets: ["latin"],
  axes: ["wdth"],
  variable: "--font-ui",
  display: "swap",
});
// SQL and other code lifted from an exam.
const code = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-code",
  display: "swap",
});

export const metadata: Metadata = {
  title: "LearnIO",
  description:
    "Build a question bank from past exams and generate practice exams.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f1efe9" },
    { media: "(prefers-color-scheme: dark)", color: "#141211" },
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
