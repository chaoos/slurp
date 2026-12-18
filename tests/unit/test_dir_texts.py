"""What a directory's listing and the file picker show, for both frontends (slurp/files.py): sorted with directories
first, the status line, what the user cannot do, the picker's files and the end of the file under its cursor, what
choosing a progress file would give (jobprogress.preview_parts)"""
from slurp import files, jobprogress


def entry(name, dir=False, size=10, mtime=1_700_000_000.0, access="rw-", acl=(), link=False, owner="me", group="g"):
  return {"name": name, "dir": dir, "size": None if dir else size, "mtime": mtime, "link": link, "mode": "drwxr-x---" if dir else "-rw-r-----",
          "owner": owner, "group": group, "access": access[:2] + ("x" if dir and access[0] == "r" else access[2]), "acl": list(acl)}


def text(parts):
  return "".join(t for t, _ in parts)


def test_sorting_directories_first(check):
  entries = [entry("b.out", size=5), entry("A.log", size=50), entry("run", dir=True), entry(".hidden", size=1),
             entry("old", dir=True, mtime=1)]
  names = lambda shown: [e["name"] for e in shown]
  check("by name (any case), the directories first", names(files.sorted_entries(entries, "name", False)) == ["old", "run", ".hidden", "A.log", "b.out"])
  check("by size, descending", names(files.sorted_entries(entries, "size", True)) == ["run", "old", "A.log", "b.out", ".hidden"])
  check("a click on another header: that one, descending (names: ascending)", files.next_sort("size", "name", False) == ("size", True)
        and files.next_sort("name", "size", True) == ("name", False))
  check("on the same header: the other direction", files.next_sort("size", "size", True) == ("size", False))
  check("hidden ones only when shown", names(files.shown_entries(entries, False)) == ["b.out", "A.log", "run", "old"])
  check("the search: a part of the name or a pattern", names(files.shown_entries(entries, True, "*.out")) == ["b.out"]
        and names(files.shown_entries(entries, True, "LO")) == ["A.log"])
  results = [entry("sub/.x"), entry("sub/y")]
  check("a search's matches: hidden by their own name", names(files.shown_results(results, False)) == ["sub/y"])


def test_marks_and_names(check):
  check("readable and writable: no marks", files.access_marks(entry("a")) == [])
  check("neither: no read, no write", files.access_marks(entry("a", access="---")) == [("no read", "bold red"), ("no write", "yellow")])
  check("a directory with /, a link with @", files.entry_name(entry("d", dir=True)) == "d/" and files.entry_name(entry("l", link=True)) == "l @")
  check("styles: a directory bold blue, a hidden or unreadable one dim", files.entry_style(entry("d", dir=True)) == "bold blue"
        and files.entry_style(entry(".x")) == "dim" and files.entry_style(entry("x", access="---")) == "dim")
  check("no size for a directory", files.size_text(entry("d", dir=True)) == "" and files.size_text(entry("f", size=2048)) == "2.0 kB")


def test_the_status_lines(check):
  entries = [entry("a"), entry("b")]
  this = entry("", dir=True, access="r-", acl=["user:bob:r-x"])
  line = text(files.dir_status(1, entries, this, "a", True))
  check("n of m, the directory's mode, owner and ACL, read-only, the search, following (the TUI's key)",
        line == "1 of 2 entries · drwxr-x---+ me:g · ACL u:bob:r-x · read-only for you · search 'a' · following (f)", line)
  check("without the key's hint (the web)", text(files.dir_status(1, entries, None, "", True, follow_hint="")) == "1 of 2 entries · following")
  closed = text(files.dir_status(0, [], entry("", dir=True, access="---"), "", False))
  check("a directory the user cannot list", closed.endswith(" · you cannot list this directory"), closed)
  many = [entry(f"f{i}") for i in range(files.DIR_LIMIT)]
  check("cut at DIR_LIMIT: said so", f"(only the first {files.DIR_LIMIT} are listed)" in text(files.dir_status(5, many, None, "", False)))
  running = text(files.search_status(3, "*.out", (4, 10), []))
  check("a search running: how far (the TUI's Esc)", running == "3 found for '*.out' here and in the subdirectories · searching: 4 directories looked at, 10 to go (Esc stops)", running)
  check("…done at its limit: said so", "stopped at 5000" in text(files.search_status(5000, "x", None, [None] * files.SEARCH_LIMIT)))


def test_the_picker(check):
  entries = [entry("run_2.log"), entry("run_1.log"), entry("out.err"), entry("sub", dir=True)]
  shown = files.pick_shown(entries, "*.log")
  check("directories stay, files filtered, directories first, by name", [e["name"] for e in shown] == ["sub", "run_1.log", "run_2.log"])
  check("its status", files.pick_status("/w", shown, entries, "*.log", hint="") == "/w: 2 of 3 files match *.log")
  tail = "x" * 300 + "\n\n" + "\n".join(f"line {i}\r\x1b[1mstep {i}\x1b[0m" for i in range(9)) + "\n"
  check("the last six lines that are not blank, without escapes and overwritten parts, 200 characters each",
        files.preview_lines(tail) == [f"step {i}" for i in range(3, 9)] and files.preview_lines("y" * 300) == ["y" * 200])


def test_what_a_progress_file_would_give(check):
  check("none", jobprogress.preview_parts("x.log", "nothing\n") == [("no n/N or M% in its end: no progress from this file", "yellow")])
  parts = jobprogress.preview_parts("x.log", "step 3/10\nstep 4/10\n")
  check("found: n/N and how many lines", text(parts) == "progress found: 4/10  (2 lines with progress in its end)", parts)
