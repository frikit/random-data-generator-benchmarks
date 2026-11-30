"""Check that the documentation a contributor is sent to still names things that exist.

Usage: python3 -I scripts/verify_contributor_docs.py [repository root, default: the current directory]

It reads the files git tracks or would track (git ls-files --cached --others --exclude-standard), so a new file
counts before its commit, and checks:

1. Links: every relative Markdown link in the checked files leads to a tracked file or directory, and every
   #anchor to a heading of the Markdown file it names.
2. Names in backticks: a name that looks like a path inside the repository is a tracked file or directory, or the
   end of one (a source file's extension may be left out); a class-like name (CamelCase) appears in a tracked file
   that is not Markdown. A path outside the repository, such as a sibling checkout, is not checked.
3. Commands: in the fenced bash blocks of every checked file and in inline code that holds a command, every
   scripts/... path exists and every --flag after it is read by that script (more under "Commands" below).
4. llms.txt: it is a plain index (a "# " title, a "> " summary, "## " sections of "- [title](link): text"
   items) whose links resolve; every tracked Markdown file is listed in it or allowed to be left out; every link of
   AGENTS.md's "Start here" section is listed.
5. docs-site/llms.txt, where there is a docs site: it has the shape of llms.txt and lists exactly the site's
   pages, each at the URL its permalink gives (url + baseurl + permalink); every page has a permalink.
6. AGENTS.md has the nine sections every repository of the family shares, and "The family" lists all eight.

Commands are read in fenced bash blocks and in inline code that holds one: scripts and their flags, the class after
--tests or testOnly, a Gradle :project:, the path after gradlew -p, mvn -f and (cd ... &&, and RDG_ variables. A
name in backticks that ends in Test must be a file's name. Links are checked in every tracked Markdown file outside
docs-site/. A directory that git ignores (build/, target/) is accepted.

Not caught: a reference-style link, a root file without an extension (gradlew), a class whose name starts with an
acronym or is one word, a build property such as coreRevision, and a -P property.

The checked files are AGENTS.md, CLAUDE.md, README.md, CONTRIBUTING.md, VERSIONING.md, every Markdown file under
docs/ and every README.md below the root, except docs-site/ and .github/. Names that are right but are not files
here, and files the checks leave alone, are listed in scripts/contributor-docs-allowlist.txt:

    name <text>          a name in backticks that is right but resolves to nothing tracked here
    unchecked <glob>     a Markdown file whose names in backticks are not checked (other libraries' names);
                         its links still are
    unlisted <glob>      a tracked Markdown file that llms.txt does not list
"""

import fnmatch
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
ALLOWLIST = ROOT / "scripts" / "contributor-docs-allowlist.txt"

PATH_EXTENSIONS = (".md", ".sh", ".py", ".kts", ".toml", ".properties", ".xml", ".json", ".yml", ".yaml", ".scala",
                   ".java", ".kt", ".sbt", ".mill", ".txt", ".conf", ".gradle", ".csv")
SOURCE_EXTENSIONS = (".java", ".kt", ".scala")
NOT_PATHS = ("~", "http:", "https:", "/", "$", "-")
# Words that keep llms.txt an index of the documentation and nothing else.
INDEX_ONLY = re.compile(r"\b(agents?|AI|LLMs?|assistants?|prompts?)\b", re.IGNORECASE)
LLMS_ITEM = re.compile(r"^- \[[^\]]+\]\(([^)\s]+)\)(: .+)?$")

failures = []


def fail(message):
    failures.append(message)


def tracked_files():
    output = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"], check=True, capture_output=True).stdout
    return sorted(name for name in output.decode("utf-8").split("\0") if name and (ROOT / name).is_file())


def read_allowlist():
    allowed = {"name": set(), "unchecked": [], "unlisted": []}
    if not ALLOWLIST.exists():
        return allowed
    for number, line in enumerate(ALLOWLIST.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        kind, _, value = line.partition(" ")
        if kind not in allowed or not value.strip():
            fail(f"{ALLOWLIST.relative_to(ROOT)}:{number}: expected 'name', 'unchecked' or 'unlisted' and a value")
            continue
        if kind == "name":
            allowed[kind].add(value.strip())
        else:
            allowed[kind].append(value.strip())
    return allowed


def matches(path, globs):
    return any(fnmatch.fnmatchcase(path, glob) for glob in globs)


def checked_files(files, allowed):
    chosen = []
    for name in files:
        if not name.endswith(".md") or name.startswith(("docs-site/", ".github/")):
            continue
        if name in ("AGENTS.md", "CLAUDE.md", "README.md", "CONTRIBUTING.md", "VERSIONING.md") \
                or name.startswith("docs/") or name.endswith("/README.md"):
            chosen.append(name)
    return chosen


def slug(heading):
    text = heading.strip().lower().replace("`", "")
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(text):
    found, seen, fenced = set(), {}, False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        heading = re.match(r"^#{1,6}\s+(.*?)\s*#*$", line)
        if heading:
            base = slug(heading.group(1))
            count = seen.get(base, 0)
            seen[base] = count + 1
            found.add(base if count == 0 else f"{base}-{count}")
        found.update(re.findall(r'<a\s+(?:name|id)="([^"]+)"', line))
    return found


def split(text, document=None):
    """The prose lines and the fenced blocks of a Markdown text, with their line numbers.

    A fence with a language inside a block means that the block above was never closed, which would hide the rest
    of the file from every check, so it fails.
    """
    prose, blocks, block, fenced, language = [], [], [], False, ""
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            if fenced and line.strip()[3:].strip() and document:
                fail(f"{document}:{number}: a fence with a language inside a code block: the block above is not closed")
            if fenced:
                blocks.append((language, block))
                block = []
            else:
                language = line.strip()[3:].strip().lower()
            fenced = not fenced
            continue
        (block if fenced else prose).append((number, line))
    if fenced and document:
        fail(f"{document}: the file ends inside a code block: a fence is not closed")
    return prose, blocks


def normalise(path):
    parts = []
    for part in path.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts)


class Repository:
    def __init__(self, files):
        self.files = set(files)
        self.directories = set()
        for name in files:
            parts = name.split("/")[:-1]
            for end in range(1, len(parts) + 1):
                self.directories.add("/".join(parts[:end]))
        self.stems = {pathlib.PurePosixPath(name).stem for name in files}
        self.words = set()
        for name in files:
            if name.endswith(".md") or pathlib.PurePosixPath(name).name == "llms.txt":
                continue  # documentation names a class; it does not define one
            try:
                text = (ROOT / name).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            self.words.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text))

    def exists(self, path):
        return path in self.files or path in self.directories

    def ends(self, path):
        suffixes = ["/" + path] + ["/" + path + extension for extension in SOURCE_EXTENSIONS]
        return any(name.endswith(tuple(suffixes)) for name in self.files) \
            or any(d.endswith("/" + path) for d in self.directories)

    def link_target(self, document, target):
        """The tracked path a relative link leads to, or None."""
        path = target.split("#", 1)[0]
        if not path:
            return document
        resolved = normalise((pathlib.PurePosixPath(document).parent / path).as_posix())
        if resolved is not None and self.exists(resolved.rstrip("/")):
            return resolved.rstrip("/")
        return None


def check_links(repository, document, prose):
    for number, line in prose:
        for target in re.findall(r"\]\(([^)\s]+)\)", re.sub(r"`[^`]*`", "", line)):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            resolved = repository.link_target(document, target)
            if resolved is None:
                fail(f"{document}:{number}: the link {target} leads to no tracked file or directory")
                continue
            anchor = target.partition("#")[2]
            if anchor and resolved.endswith(".md") and resolved in repository.files:
                if anchor not in anchors((ROOT / resolved).read_text(encoding="utf-8")):
                    fail(f"{document}:{number}: the link {target} names a heading that {resolved} does not have")


def check_names(repository, document, prose, allowed):
    directory = pathlib.PurePosixPath(document).parent
    for number, line in prose:
        for token in re.findall(r"`([^`\n]+)`", line):
            if token in allowed["name"] or token.startswith(NOT_PATHS):
                continue
            for variable in re.findall(r"\bRDG_[A-Z0-9_]+\b", token):
                if variable not in repository.words:
                    fail(f"{document}:{number}: `{variable}` is read by no tracked source, build or script file")
            if " " in token and ("scripts/" in token or "gradlew" in token):
                check_command_line(repository, document, number, token)
            name = token[2:] if token.startswith("./") else token
            is_directory = name.endswith("/")
            name = name.rstrip("/")
            if re.search(r"[\s<>*$=(){}:,\"'|\[\]]", token) or "..." in token or "…" in token:
                continue
            if re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){2,}", name):
                continue  # a package name, such as io.github.frikit.rdg.scala
            if "/" in name or is_directory or name.endswith(PATH_EXTENSIONS):
                if not re.fullmatch(r"[\w.@+-]+(/[\w.@+-]+)*", name) or not pathlib.PurePosixPath(name).stem.strip("."):
                    continue
                relative = normalise((directory / name).as_posix())
                if name.startswith("../") and (relative is None or re.search(r"(^|/)random-data-generator-[a-z-]+$", name)):
                    continue  # outside the repository, such as a sibling checkout
                if repository.exists(name) or (relative and repository.exists(relative)) or repository.ends(name):
                    continue
                if subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", name + "/x"]).returncode == 0:
                    continue  # a directory that git ignores, such as build output
                fail(f"{document}:{number}: `{token}` is not a tracked path here (or list it as a name in "
                     f"{ALLOWLIST.relative_to(ROOT)})")
            elif re.fullmatch(r"@?[A-Z][a-z0-9]+(?:[A-Z][A-Za-z0-9]*)+", name):
                bare = name.lstrip("@")
                if bare.endswith("Test") and not name.startswith("@"):
                    if bare not in repository.stems:
                        fail(f"{document}:{number}: `{token}` names a test class that no tracked file defines")
                elif bare not in repository.words and bare not in repository.stems:
                    fail(f"{document}:{number}: `{token}` appears in no tracked source, build or script file (or "
                         f"list it as a name in {ALLOWLIST.relative_to(ROOT)})")


def check_command_line(repository, document, number, code):
    for script in re.findall(r"(?:\./)?(scripts/[\w./-]+\w)", code):
        if script not in repository.files:
            fail(f"{document}:{number}: the command names {script}, which is not tracked")
            continue
        body = (ROOT / script).read_text(encoding="utf-8", errors="replace")
        after = re.split(r"&&|\||;", code.split(script, 1)[1])[0]
        for flag in re.findall(r"(?<![\w-])(--[a-z][\w-]*)", after):
            if flag not in body:
                fail(f"{document}:{number}: {script} does not read {flag}")
    for dotted in re.findall(r"(?:--tests|testOnly)\s+['\"]?\*?([\w.]+)", code):
        name = dotted.rsplit(".", 1)[-1]
        if name[:1].isupper() and name not in repository.stems:
            fail(f"{document}:{number}: the command names the test class {name}, which no tracked file defines")
    if "gradlew" in code:
        for project in re.findall(r"(?:^|\s):([\w-]+):\w+", code):
            if not repository.exists(project):
                fail(f"{document}:{number}: the command names the Gradle project :{project}, which is no tracked directory")
        for path in re.findall(r"\s-p\s+([\w./-]+)", code):
            if path.strip("./") and not repository.exists(path.rstrip("/")):
                fail(f"{document}:{number}: the command names {path}, which is not tracked")
    if re.search(r"\bmvn\b", code):
        for path in re.findall(r"\s-f\s+([\w./-]+)", code):
            if not repository.exists(path):
                fail(f"{document}:{number}: the command names {path}, which is not tracked")
    for path in re.findall(r"\(cd ([\w./-]+) &&", code):
        if not repository.exists(path.rstrip("/")):
            fail(f"{document}:{number}: the command names {path}, which is not tracked")
    for variable in re.findall(r"\b(RDG_[A-Z0-9_]+)\b", code):
        if variable not in repository.words:
            fail(f"{document}:{number}: `{variable}` is read by no tracked source, build or script file")


def check_commands(repository, document, blocks):
    for language, block in blocks:
        if language not in ("bash", "sh", "shell", "console", "zsh"):
            continue  # output, source code and plain text are not commands
        for number, line in block:
            check_command_line(repository, document, number, line.split(" #", 1)[0])


REQUIRED_SECTIONS = ("Rules that are never negotiable", "Start here", "Before the first command", "Repository layout",
                     "Commands", "How to work", "Definition of done", "The family", "When you are stuck")
FAMILY = ("core", "java", "kotlin", "scala", "benchmarks", "java-examples", "kotlin-examples", "scala-examples")


def check_shape():
    agents = ROOT / "AGENTS.md"
    if not agents.exists():
        fail("AGENTS.md: missing")
        return
    text = agents.read_text(encoding="utf-8")
    headings = [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]
    for section in REQUIRED_SECTIONS:
        if section not in headings:
            fail(f"AGENTS.md: the section '## {section}' is missing")
    family = text.partition("## The family")[2].partition("\n## ")[0]
    for name in FAMILY:
        if f"[random-data-generator-{name}](" not in family:
            fail(f"AGENTS.md: 'The family' does not list random-data-generator-{name}")


def section_links(text, title):
    """The relative links of one '## ' section of a Markdown text."""
    links, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower() == title.lower()
            continue
        if inside:
            links += [t for t in re.findall(r"\]\(([^)\s]+)\)", line) if not t.startswith(("http:", "https:"))]
    return links


def check_index(repository, files, allowed):
    index = ROOT / "llms.txt"
    if not index.exists():
        fail("llms.txt: missing; it indexes the repository's documentation")
        return
    lines = index.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# "):
        fail("llms.txt:1: the first line is the '# ' title")
    if len(lines) < 3 or not lines[2].startswith("> "):
        fail("llms.txt:3: the summary is a '> ' line after the title and a blank line")
    listed = set()
    for number, line in enumerate(lines, 1):
        word = INDEX_ONLY.search(line.replace("AGENTS.md", "").replace("llms.txt", ""))
        if word:
            fail(f"llms.txt:{number}: the index lists the documentation and says nothing else: '{word.group(0)}'")
        if number <= 3 or not line.strip() or line.startswith("## "):
            continue
        item = LLMS_ITEM.match(line)
        if not item:
            fail(f"llms.txt:{number}: expected a '## ' section or a '- [title](link): text' item")
            continue
        target = item.group(1)
        if target.startswith(("http://", "https://")):
            continue
        resolved = repository.link_target("llms.txt", target)
        if resolved is None:
            fail(f"llms.txt:{number}: the link {target} leads to no tracked file")
        else:
            listed.add(resolved)
    for name in files:
        if name.endswith(".md") and name not in listed and not matches(name, allowed["unlisted"]):
            fail(f"llms.txt: {name} is not listed (or list it as unlisted in {ALLOWLIST.relative_to(ROOT)})")
    agents = ROOT / "AGENTS.md"
    if agents.exists():
        for target in section_links(agents.read_text(encoding="utf-8"), "Start here"):
            resolved = repository.link_target("AGENTS.md", target)
            if resolved is not None and resolved.endswith(".md") and resolved not in listed:
                fail(f"llms.txt: {resolved}, a 'Start here' target of AGENTS.md, is not listed")


def front_matter(text):
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    values = {}
    for line in text[4:end].splitlines():
        key, _, value = line.partition(":")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def check_site_index(files):
    config = ROOT / "docs-site" / "_config.yml"
    if not config.exists():
        return
    index = ROOT / "docs-site" / "llms.txt"
    if not index.exists():
        fail("docs-site/llms.txt: missing; it indexes the site's pages")
        return
    config_text = config.read_text(encoding="utf-8")
    settings = front_matter("---\n" + config_text + "\n---")
    excluded = []
    for line in config_text.partition("\nexclude:")[2].splitlines()[1:]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s+-\s+(\S+)\s*$", line)
        if not item:
            break  # the next key ends the list
        excluded.append(item.group(1))
    site = settings.get("url", "").rstrip("/") + settings.get("baseurl", "").rstrip("/")
    expected = set()
    for name in files:
        if name.startswith("docs-site/") and name.endswith(".md"):
            if name[len("docs-site/"):] in excluded:
                continue
            permalink = front_matter((ROOT / name).read_text(encoding="utf-8")).get("permalink")
            if permalink:
                expected.add(site + permalink)
            else:
                fail(f"{name}: a page of the site needs a permalink (or _config.yml excludes it)")
    lines = index.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# "):
        fail("docs-site/llms.txt:1: the first line is the '# ' title")
    if len(lines) < 3 or not lines[2].startswith("> "):
        fail("docs-site/llms.txt:3: the summary is a '> ' line after the title and a blank line")
    given = set()
    for number, line in enumerate(lines, 1):
        if INDEX_ONLY.search(line):
            fail(f"docs-site/llms.txt:{number}: the index lists the pages and says nothing else")
        if number <= 3 or not line.strip() or line.startswith("## "):
            continue
        item = LLMS_ITEM.match(line)
        if item:
            given.add(item.group(1))
        else:
            fail(f"docs-site/llms.txt:{number}: expected a '## ' section or a '- [title](link): text' item")
    for url in sorted(expected - given):
        fail(f"docs-site/llms.txt: the page {url} is not listed")
    for url in sorted(given - expected):
        fail(f"docs-site/llms.txt: {url} is not the URL of a page of the site")


def main():
    files = tracked_files()
    allowed = read_allowlist()
    repository = Repository(files)
    documents = checked_files(files, allowed)
    for other in files:
        if other.endswith(".md") and not other.startswith("docs-site/") and other not in documents:
            check_links(repository, other, split((ROOT / other).read_text(encoding="utf-8"), other)[0])
    check_shape()
    for document in documents:
        prose, blocks = split((ROOT / document).read_text(encoding="utf-8"), document)
        check_links(repository, document, prose)
        if not matches(document, allowed["unchecked"]):
            check_names(repository, document, prose, allowed)
        check_commands(repository, document, blocks)
    check_index(repository, files, allowed)
    check_site_index(files)
    if failures:
        for message in failures:
            print(message, file=sys.stderr)
        sys.exit(f"{len(failures)} documentation names do not resolve.")
    print(f"Documentation names verified: {len(documents)} files, their links, names and commands, and llms.txt.")


if __name__ == "__main__":
    main()
