import assert from "node:assert/strict";
import test from "node:test";
import { isNewer, REPO, updateFrom } from "../src/release.ts";

const release = (version = "1.10.0", asset = {}, extra = {}) => ({
  tag_name: `v${version}`,
  assets: [
    {
      name: "DeckPalette.zip",
      digest: `sha256:${"b".repeat(64)}`,
      browser_download_url: `https://github.com/${REPO}/releases/download/v${version}/DeckPalette.zip`,
      ...asset,
    },
  ],
  ...extra,
});

test("versions compare as numbers", () => {
  assert.ok(isNewer("1.10.0", "1.9.9"));
  assert.ok(isNewer("v2.0.0", "1.99.99"));
  assert.ok(!isNewer("1.2.3", "1.2.3"));
  assert.ok(!isNewer("1.2.3", "1.3.0"));
  assert.ok(!isNewer("latest", "0.1.0"));
});

test("a newer release is offered with its checksum", () => {
  assert.deepEqual(updateFrom(release(), "1.9.0"), {
    version: "1.10.0",
    url: `https://github.com/${REPO}/releases/download/v1.10.0/DeckPalette.zip`,
    sha256: "b".repeat(64),
  });
  assert.equal(updateFrom(release(), "1.10.0"), undefined);
});

test("unsafe or unfinished releases are refused", () => {
  for (const bad of [
    release("1.0.0", { digest: null }),
    release("1.0.0", { browser_download_url: "https://example.com/x.zip" }),
    release("1.0.0", { name: "other.zip" }),
    release("1.0.0", {}, { prerelease: true }),
    release("1.0.0", {}, { draft: true }),
    { message: "Not Found" },
    null,
  ])
    assert.equal(updateFrom(bad, "0.1.0"), undefined);
});
