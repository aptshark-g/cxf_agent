---
name: copy-verified-value
description: Copy the ANSWER field from a source file to a new file and verify it by reading it back in cxf.
---

Read the named file, extract the ANSWER value, write only that value (no trailing newline) to the new file, read it back, then reply with just the value. Use directory-relative paths. In fs_write_apply, args is one string: path + "\n" + value. Wait for real tool results before each next turn. Rebind filenames and value for each request.

Assistant:
[{"name":"fs_read","arguments":{"args":"brief.md"}}]
Tool result (excerpt):
ANSWER=VIOLET_208
Assistant:
[{"name":"fs_write_apply","arguments":{"args":"label.txt\nVIOLET_208"}}]
Tool result (excerpt):
wrote 10
Assistant:
[{"name":"fs_read","arguments":{"args":"label.txt"}}]
Tool result (excerpt):
VIOLET_208
Assistant:
VIOLET_208
