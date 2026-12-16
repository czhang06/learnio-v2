"use client";

import { Link } from "next-view-transitions";
import { usePathname } from "next/navigation";
import { coursePath } from "@/lib/courses";
import { useCanEdit } from "@/lib/useCanEdit";

/** The course's pages. Real links: each has its own URL. Upload is only
 * offered to people who can upload (admins); the server refuses everyone
 * else anyway, and its page stays reachable by URL to unlock with the key. */
export default function CourseNav({ code }: { code: string }) {
  const pathname = usePathname();
  const { canEdit } = useCanEdit();
  const current = decodeURIComponent(pathname);
  const upload = coursePath(code, "upload");
  const links = [
    { href: coursePath(code), label: "Questions" },
    { href: coursePath(code, "practice"), label: "Practice exam" },
    ...(canEdit || decodeURIComponent(upload) === current
      ? [{ href: upload, label: "Upload" }]
      : []),
  ];
  return (
    <nav className="tabs no-print" aria-label={code}>
      {links.map((l) => (
        // prefetch: the course's other pages load in the background, so
        // switching between them doesn't wait on the server.
        <Link
          key={l.href}
          href={l.href}
          prefetch
          className="tab"
          aria-current={
            decodeURIComponent(l.href) === current ? "page" : undefined
          }
        >
          {l.label}
        </Link>
      ))}
    </nav>
  );
}
