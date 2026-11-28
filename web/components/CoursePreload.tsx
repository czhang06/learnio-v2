import Preload from "@/components/Preload";
import type { Course } from "@/lib/api";
import { imageUrl } from "@/lib/api";
import { serverListQuestions } from "@/lib/server-api";

/** Per course, how many of the first questions' images to fetch ahead. */
const PER_COURSE = 3;

/** On the home page: warm up each course's first questions. The question
 * pages themselves are already cached on the server (the same request the
 * course page makes), so this only fetches their images into the browser. */
export default async function CoursePreload({ courses }: { courses: Course[] }) {
  const pages = await Promise.all(courses.map((c) => serverListQuestions(c.code, undefined)));
  const images = pages.flatMap((page) =>
    (page?.items ?? [])
      .filter((q) => q.image_url)
      .slice(0, PER_COURSE)
      .map((q) => imageUrl(q.image_url!))
  );
  return images.length ? <Preload images={images} /> : null;
}
