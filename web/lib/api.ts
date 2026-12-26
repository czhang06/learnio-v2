import { getAdminKey } from "@/lib/adminKey";

const API_URL: string = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** The saved admin key as a header, for the writes a read-only demo guards. */
function adminHeaders(): Record<string, string> {
  const key = getAdminKey();
  return key ? { "X-Admin-Key": key } : {};
}

export interface Course {
  id: number;
  code: string;
  name: string;
}

export interface Question {
  id: number;
  text: string;
  /** Setup printed before an earlier question that this one depends on too
   * (the code or scenario it asks about), shown above it. */
  context?: string | null;
  topics: string[];
  /** Path under the API of a PNG of the question as printed, when there is one. */
  image_url?: string | null;
  /** CSS size to show the image at; it shrinks to fit narrower columns. */
  image_width?: number | null;
  image_height?: number | null;
}

/** Absolute URL for a path the API returned. */
export function apiUrl(path: string): string {
  return API_URL + path;
}

/** Where the browser loads a question image from: this app's own origin,
 * which proxies to the API and lets the CDN cache it (see next.config.js). */
export function imageUrl(path: string): string {
  const prefix = "/api/images/";
  return path.startsWith(prefix) ? "/q-images/" + path.slice(prefix.length) : apiUrl(path);
}

export interface QuestionPage {
  items: Question[];
  next_cursor: number | null;
}

export type DocumentStatus = "queued" | "processing" | "needs_review" | "published" | "failed";

export interface DocumentOut {
  id: number;
  filename: string;
  status: DocumentStatus;
  question_count: number;
  error: string | null;
}

/** True once ingestion has stopped changing the document. */
export function isSettled(doc: DocumentOut): boolean {
  return doc.status === "published" || doc.status === "failed" || doc.status === "needs_review";
}

export interface Exam {
  course_code: string;
  questions: Question[];
  /** Set for signed-in users: the attempt to mark answers against. */
  attempt_id?: number | null;
}

export type Result = "right" | "wrong" | "skipped";

export interface Tally {
  right: number;
  wrong: number;
  skipped: number;
  unmarked: number;
}

export interface AttemptSummary {
  id: number;
  course_code: string;
  created_at: string;
  submitted_at: string | null;
  tally: Tally;
}

export interface Attempt extends AttemptSummary {
  topics: string[];
  questions: (Question & { result: Result | null })[];
  by_topic: { topic: string; right: number; wrong: number }[];
}

export interface Me {
  id: number;
  email: string;
  name: string;
  picture: string;
  is_admin: boolean;
  courses: Course[];
}

export interface ExamParams {
  course_code: string;
  topics: string[];
  num_questions: number;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** Turn a FastAPI error body ({detail: string | [{loc,msg}]}) into readable text. */
function describeDetail(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const parts: string[] = [];
    for (const d of detail) {
      if (d && typeof d === "object") {
        const rec = d as { loc?: unknown; msg?: unknown };
        const loc = Array.isArray(rec.loc) ? rec.loc.filter((x) => x !== "body").join(".") : "";
        const msg = typeof rec.msg === "string" ? rec.msg : "invalid value";
        parts.push(loc ? loc + ": " + msg : msg);
      }
    }
    return parts.length > 0 ? parts.join("; ") : null;
  }
  return null;
}

let apiToken: string | null = null;

/** The signed-in user's API token (from the NextAuth session), or null for guests. */
export function setApiToken(token: string | null): void {
  apiToken = token;
}

/** Plain-language errors: say what happened and what to do, never the API's
 * address or a bare status code. */
const UNREACHABLE =
  "LearnIO's server didn't answer. Check your connection, then try again in a moment.";

function failedMessage(status: number): string {
  if (status === 401 || status === 403)
    return "You're not allowed to do that. Try signing in again.";
  if (status === 404) return "That isn't here any more. Refresh the page and try again.";
  if (status === 429) return "Too many requests at once. Wait a moment, then try again.";
  if (status >= 500) return "The server hit a problem (" + status + "). Try again in a moment.";
  return "That didn't work (" + status + "). Try again.";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  const headers = new Headers(init?.headers);
  if (apiToken && !headers.has("Authorization")) headers.set("Authorization", "Bearer " + apiToken);
  try {
    res = await fetch(API_URL + path, { ...init, headers });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) {
    let message = failedMessage(res.status);
    try {
      const body: unknown = await res.json();
      if (body && typeof body === "object") {
        const text = describeDetail((body as { detail?: unknown }).detail);
        if (text) message = text;
      }
    } catch {
      // non-JSON error body; keep the generic message
    }
    throw new ApiError(message, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function errorMessage(err: unknown): string {
  if (err instanceof Error) return err.message;
  return "Something went wrong";
}

export interface Mode {
  read_only: boolean;
}

/** Whether the API is a read-only demo (adding courses and uploads need the admin key). */
export function getMode(): Promise<Mode> {
  return request<Mode>("/api/mode");
}

/** True when the API accepts this admin key. */
export async function checkAdminKey(key: string): Promise<boolean> {
  let res: Response;
  try {
    res = await fetch(API_URL + "/api/admin/check", { method: "POST", headers: { "X-Admin-Key": key } });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (res.status === 204) return true;
  if (res.status === 403) return false;
  throw new ApiError(failedMessage(res.status), res.status);
}

export function listCourses(): Promise<Course[]> {
  return request<Course[]>("/api/courses");
}

export function createCourse(code: string, name: string, topics: string[]): Promise<Course> {
  return request<Course>("/api/courses", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...adminHeaders() },
    body: JSON.stringify({ code, name, topics }),
  });
}

/** Topics in dictionary order, ignoring case: "determinants" before "SVD". */
export function sortTopics(topics: string[]): string[] {
  return [...topics].sort((a, b) => a.localeCompare(b, "en", { sensitivity: "base" }));
}

export function listTopics(code: string): Promise<string[]> {
  return request<string[]>("/api/courses/" + encodeURIComponent(code) + "/topics").then(sortTopics);
}

export function uploadDocument(
  courseCode: string,
  kind: string,
  clientId: string,
  file: File
): Promise<DocumentOut> {
  const form = new FormData();
  form.append("course_code", courseCode);
  form.append("kind", kind);
  form.append("client_id", clientId);
  form.append("file", file);
  return request<DocumentOut>("/api/documents", { method: "POST", headers: adminHeaders(), body: form });
}

export function getDocument(id: number): Promise<DocumentOut> {
  return request<DocumentOut>("/api/documents/" + id);
}

/** Poll an uploaded document until its ingestion job finishes or `timeoutMs` passes. */
export async function waitForDocument(
  doc: DocumentOut,
  { intervalMs = 1500, timeoutMs = 180_000 }: { intervalMs?: number; timeoutMs?: number } = {}
): Promise<DocumentOut> {
  const deadline = Date.now() + timeoutMs;
  let current = doc;
  while (!isSettled(current) && Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
    current = await getDocument(current.id);
  }
  return current;
}

export interface QuestionQuery {
  courseCode: string;
  topic?: string;
  after?: number | null;
  limit?: number;
}

export function listQuestions(q: QuestionQuery): Promise<QuestionPage> {
  const params = new URLSearchParams();
  params.set("course_code", q.courseCode);
  if (q.topic) params.set("topic", q.topic);
  if (q.after !== undefined && q.after !== null) params.set("after", String(q.after));
  params.set("limit", String(q.limit ?? 20));
  return request<QuestionPage>("/api/questions?" + params.toString());
}

export function generateExam(params: ExamParams, clientId: string): Promise<Exam> {
  return request<Exam>("/api/exams?client_id=" + encodeURIComponent(clientId), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}

export function getMe(): Promise<Me> {
  return request<Me>("/api/me");
}

export function setFollowing(code: string, follow: boolean): Promise<void> {
  return request<void>("/api/me/courses/" + encodeURIComponent(code), { method: follow ? "PUT" : "DELETE" });
}

export function listSaved(courseCode?: string): Promise<Question[]> {
  return request<Question[]>("/api/me/saved" + (courseCode ? "?course_code=" + encodeURIComponent(courseCode) : ""));
}

export function setSaved(questionId: number, saved: boolean): Promise<void> {
  return request<void>("/api/me/saved/" + questionId, { method: saved ? "PUT" : "DELETE" });
}

export function markAnswer(attemptId: number, questionId: number, result: Result | null): Promise<void> {
  return request<void>("/api/attempts/" + attemptId + "/answers/" + questionId, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ result }),
  });
}

export function submitAttempt(attemptId: number): Promise<Attempt> {
  return request<Attempt>("/api/attempts/" + attemptId + "/submit", { method: "POST" });
}

export function getAttempt(attemptId: number): Promise<Attempt> {
  return request<Attempt>("/api/attempts/" + attemptId);
}

export function listAttempts(courseCode: string): Promise<AttemptSummary[]> {
  return request<AttemptSummary[]>("/api/attempts?course_code=" + encodeURIComponent(courseCode));
}

export function retryAttempt(attemptId: number): Promise<Exam> {
  return request<Exam>("/api/attempts/" + attemptId + "/retry", { method: "POST" });
}

export interface TopicScore {
  topic: string;
  right: number;
  wrong: number;
}

/** How the signed-in user has done in a course, by topic, over every practice exam. */
export interface CoursePlan {
  course_code: string;
  attempts: number;
  /** Weakest first; only topics with marked answers. */
  topics: TopicScore[];
}

export function getStudyPlan(): Promise<CoursePlan[]> {
  return request<CoursePlan[]>("/api/study-plan");
}
