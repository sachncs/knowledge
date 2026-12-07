---
type: Rule
title: Files, Sockets, and similar Stateful Resources
description: Rule requiring explicit closing of files, sockets, and similar stateful resources, preferably via the with statement or contextlib.closing, with reasons against relying on destructors for cleanup.
tags:
  - resources
  - files
  - with-statement
  - cleanup
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#files
    title: 'Google Python Style Guide: Files, Sockets, and similar Stateful Resources'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.11 Files, Sockets, and similar Stateful Resources
  digest: 5f460a13dda3a15bca0851f59e0d2d7c490ed13d7e33506056f581cad98be52b
  text: f49182ce0fffd8ab32a5f94f5f95c35e75ce98abb47eae6d678e084272082af5
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 7d080d73b0365f81204f3ff79a2ed67d95939ff9a674b4e5302f98bfae629fe3
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

## Rule

Explicitly close files and sockets when done with them. This extends to closeable resources that internally use sockets, such as database connections, and to other resources that must be closed in a similar fashion. Examples include:[^google-python-style-guide]

- [mmap](https://docs.python.org/3/library/mmap.html) mappings
- [h5py File objects](https://docs.h5py.org/en/stable/high/file.html)
- [matplotlib.pyplot figure windows](https://matplotlib.org/2.1.0/api/_as_gen/matplotlib.pyplot.close.html)

## Downsides of leaving resources open

- They may consume limited system resources, such as file descriptors. Code that deals with many such objects may exhaust those resources unnecessarily if they are not returned to the system promptly.
- Holding files open may prevent other actions such as moving or deleting them, or unmounting a filesystem.
- Files and sockets shared throughout a program may inadvertently be read from or written to after logically being closed. If they are actually closed, such attempts raise exceptions, making the problem known sooner.

## Do not rely on destructors

Files and sockets (and some similar resources) are automatically closed when the object is destructed, but coupling the object's lifetime to the state of the resource is poor practice:

- There are no guarantees as to when the runtime will invoke `__del__`. Different Python implementations use different memory management techniques, such as delayed garbage collection, which may increase the object's lifetime arbitrarily and indefinitely.
- Unexpected references to the file, e.g. in globals or exception tracebacks, may keep it around longer than intended.

Relying on finalizers for automatic cleanup with observable side effects has repeatedly led to major problems across many decades and multiple languages (the guide cites an article about Java finalizers).

## Preferred: the `with` statement

```python
with open("hello.txt") as hello_file:
    for line in hello_file:
        print(line)
```

## File-like objects without `with` support

Use `contextlib.closing()`:

```python
import contextlib

with contextlib.closing(urllib.urlopen("http://www.python.org/")) as front_page:
    for line in front_page:
        print(line)
```

## Exception

In rare cases where context-based resource management is infeasible, code documentation must explain clearly how resource lifetime is managed.

[^google-python-style-guide]: Google Python Style Guide, section "Files, Sockets, and similar Stateful Resources"
