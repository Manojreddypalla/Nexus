import assert from "node:assert/strict";
import test from "node:test";
import { stripTerminalEscapes } from "../src/lib/terminalText.ts";

test("OSC shell integration markers preserve command output between ST terminators", () => {
  const raw = "\x1b]3008;type=command\x1b\\NEXUS_CHECK\r\nhoney\r\n\x1b]3008;exit=success\x1b\\\x1b]3008;type=shell\x1b\\\x1b[?2004h\x1b]0;honey@server: ~\x07$ ";
  assert.equal(stripTerminalEscapes(raw), "NEXUS_CHECK\nhoney\n$ ");
});

test("ANSI color and BEL-terminated titles preserve ordinary text", () => {
  assert.equal(stripTerminalEscapes("\x1b]0;title\x07\x1b[32mhello\x1b[0m\r\n"), "hello\n");
});

test("an OSC marker split across messages can be completed without losing output", () => {
  const partial = stripTerminalEscapes("before\n\x1b]3008;type=");
  assert.equal(stripTerminalEscapes(partial + "command\x1b\\after\n\x1b]3008;end\x1b\\"), "before\nafter\n");
});
