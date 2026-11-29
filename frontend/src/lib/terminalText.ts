export function stripTerminalEscapes(value: string): string {
  return value
    .replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, "")
    // OSC can end with BEL or ST. Stop at the FIRST terminator so shell
    // integration markers around a command never swallow its output.
    .replace(/\x1b\][\s\S]*?(?:\x07|\x1b\\)/g, "")
    .replace(/\r/g, "");
}
