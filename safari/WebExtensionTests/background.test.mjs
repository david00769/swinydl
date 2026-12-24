import assert from "node:assert/strict";
import test from "node:test";
import { loadBackground } from "./load-background.mjs";

const bg = loadBackground();

test("normalizeDate keeps only the calendar date", () => {
  assert.equal(bg.normalizeDate("2026-04-01T10:00:00Z"), "2026-04-01");
  assert.equal(bg.normalizeDate("Starts 2026-12-31 late"), "2026-12-31");
  assert.equal(bg.normalizeDate(""), null);
  assert.equal(bg.normalizeDate(null), null);
  assert.equal(bg.normalizeDate("no date here"), null);
});

test("extractLessonId reads a lesson-like id from a URL", () => {
  assert.equal(
    bg.extractLessonId("https://echo.example.test/ess/portal/presentation/1a2b3c4d-1111-2222-3333-444455556666"),
    "1a2b3c4d-1111-2222-3333-444455556666"
  );
  assert.equal(bg.extractLessonId("https://echo.example.test/ess/portal/presentation/short"), null);
  assert.equal(bg.extractLessonId(null), null);
});

test("sanitizeUrl redacts secret query values and leaves the rest", () => {
  const cleaned = bg.sanitizeUrl("https://echo.example.test/a?token=invented-secret&page=2&Signature=invented-sig");
  assert.ok(!cleaned.includes("invented-secret"));
  assert.ok(!cleaned.includes("invented-sig"));
  assert.ok(cleaned.includes("page=2"));
  assert.equal(bg.sanitizeUrl("not a url"), "not a url");
});

test("sanitizeDebugValue drops cookie fields and redacts secrets in any string", () => {
  const cleaned = bg.sanitizeDebugValue({
    cookies: [{ name: "s", value: "invented-cookie-value" }],
    storageValue: "invented-storage",
    note: "Bearer invented-bearer-token and session=invented-session-id",
    link: "https://echo.example.test/x?access_token=invented-access",
    nested: [{ hiddenInputValue: "invented-hidden", title: "Week 1" }],
  });
  const text = JSON.stringify(cleaned);
  for (const secret of [
    "invented-cookie-value", "invented-storage", "invented-bearer-token",
    "invented-session-id", "invented-access", "invented-hidden",
  ]) {
    assert.ok(!text.includes(secret), `${secret} survived`);
  }
  assert.ok(text.includes("Week 1"));
});

test("an unknown message type is refused, and open-output no longer exists", async () => {
  assert.equal((await bg.handleMessageUnsafe({ type: "open-output", path: "/tmp" }, {})).ok, false);
});

test("a course link without a server address is refused, not sent to a default server", async () => {
  await assert.rejects(() => bg.discoverCourse("section/abc123"), /no server address/);
});

test("job cookies are only those the browser would send to the course and source pages", async () => {
  const asked = [];
  const scoped = loadBackground({
    cookies: {
      getAll: async (query) => {
        asked.push(query);
        return [{ name: "s", value: "invented-value", domain: ".example.test", path: "/", secure: true, httpOnly: true }];
      },
    },
  });
  const cookies = await scoped.exportCookies(["https://echo.example.test/a", "not a url", "https://lms.example.test/b"]);
  assert.deepEqual(asked.map((q) => Object.keys(q)), [["url"], ["url"]]);
  assert.deepEqual(asked.map((q) => q.url), ["https://echo.example.test/a", "https://lms.example.test/b"]);
  assert.equal(cookies.length, 1, "the same cookie from both pages is kept once");
});

test("merging page contexts joins frames, drops repeats and repeated lesson candidates", () => {
  const merged = bg.mergePageContexts(
    { pageUrl: "https://a.example.test/", pageTitle: "Top", embeddedUrls: ["https://e.example.test/1"], lessonCandidates: [{ url: "https://l/1" }] },
    { context: { embeddedUrls: ["https://e.example.test/1", "https://e.example.test/2"], lessonCandidates: [{ url: "https://l/1" }, { url: "https://l/2" }] } }
  );
  assert.equal(merged.pageTitle, "Top");
  assert.deepEqual(Array.from(merged.embeddedUrls), ["https://e.example.test/1", "https://e.example.test/2"]);
  assert.equal(merged.lessonCandidates.length, 2);
});

test("a course title is never a placeholder", () => {
  assert.equal(bg.isPlaceholderCourseTitle("Untitled Course"), true);
  assert.equal(bg.isPlaceholderCourseTitle("Intro to Testing"), false);
  assert.equal(bg.bestCourseTitle({ course_title: "Untitled Course", lessons: [] }, { titleCandidates: [], pageTitle: "", textSnippets: [] }), "EchoVideo Course");
  assert.equal(bg.bestCourseTitle({ course_title: "Untitled Course", lessons: [] }, { titleCandidates: ["Intro to Testing"] }), "Intro to Testing");
});

test("the debug export carries no cookie, storage value, token or hidden field", () => {
  const log = bg.buildDebugLog({
    tab: { url: "https://lms.example.test/c?token=invented-tab-token", title: "Page" },
    context: {
      pageUrl: "https://lms.example.test/c", pageTitle: "Page", pageText: "Bearer invented-bearer",
      pageUrls: [], iframeUrls: [], anchorUrls: [], formActionUrls: [], dataUrls: [], inputUrls: [],
      embeddedUrls: [], storageUrls: ["https://x.example.test/?session=invented-session"], mediaLinks: [],
      titleCandidates: [], textSnippets: [], lessonCandidates: [],
    },
    courseUrl: "https://echo.example.test/section/x?code=invented-code",
    error: null,
  });
  const text = JSON.stringify(log);
  for (const secret of ["invented-tab-token", "invented-bearer", "invented-session", "invented-code"]) {
    assert.ok(!text.includes(secret), `${secret} reached the debug export`);
  }
  assert.equal(log.privacy.sanitized, true);
});
