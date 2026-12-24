import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { loadBackground } from "./load-background.mjs";

const bg = loadBackground();
const fixtures = new URL("../../tests/fixtures/", import.meta.url);
const read = (name) => JSON.parse(readFileSync(new URL(name, fixtures), "utf8"));
const expected = read("expected_discovery.json");

// Values built inside the script's own context have that context's prototypes; compare plain data.
const plain = (value) => JSON.parse(JSON.stringify(value));

function lessonView(lesson) {
  return {
    lesson_id: lesson.lesson_id,
    title: lesson.title,
    date: lesson.date,
    lesson_url: lesson.lesson_url,
    index: lesson.index,
    assets: lesson.assets.map(({ kind, url, label, ext }) => ({ kind, url, label, ext })),
  };
}

test("the classic course reads the same as the Python parser reads it", () => {
  const course = bg.parseClassicLessons(read("classic_section.json"), "https://x.example.test/s", "https://x.example.test", "s");
  assert.deepEqual(
    plain({ course_id: course.course_id, course_title: course.course_title, lessons: course.lessons.map(lessonView) }),
    expected.classic
  );
});

test("the cloud course reads the same as the Python parser reads it", () => {
  const course = bg.parseCloudLessons(expected.cloud_host, read("cloud_syllabus.json"), "https://x.example.test/s", "s");
  assert.deepEqual(
    plain({ course_title: course.course_title, lessons: course.lessons.map(lessonView) }),
    expected.cloud
  );
});
