"""Check published refs before changing release aliases or creating a GitHub release."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

STABLE = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def output(*args: str) -> str:
    return subprocess.check_output(args, text=True)


def main(tag: str, mode: str) -> str:
    source = os.environ["SOURCE_SHA"]
    repository = os.environ["GITHUB_REPOSITORY"]
    refs = {
        ref: sha
        for sha, ref in (
            line.split("\t")
            for line in output(
                "git", "ls-remote", "origin", "refs/heads/master", "refs/tags/v*"
            ).splitlines()
        )
    }
    if mode == "automatic" and refs.get("refs/heads/master") != source:
        sys.exit("The requested release commit is no longer the master tip.")
    tag_ref = f"refs/tags/{tag}"
    target = refs.get(f"{tag_ref}^{{}}", refs.get(tag_ref))
    if target != source and (target is not None or mode == "manual"):
        sys.exit(f"{tag} does not point to the tested commit {source}.")
    version = STABLE.fullmatch(tag)
    if version:
        current = tuple(map(int, version.groups()))
        for ref in refs:
            other = STABLE.fullmatch(ref.removeprefix("refs/tags/"))
            if other and tuple(map(int, other.groups())) > current:
                sys.exit(f"A newer stable tag already exists at {ref}.")
    if mode == "manual":
        return "tagged"

    # Our stable tag has already been validated and is safe in the jq selector.
    if version is None:
        sys.exit("A release-notes request must use a stable vX.Y.Z version.")
    existing = output(
        "gh", "api", "--paginate", f"repos/{repository}/releases?per_page=100",
        "--jq", f'.[] | select(.tag_name == "{tag}") | @json',
    ).strip()
    if existing:
        release = json.loads(existing)
        notes = Path(f"releases/{tag}.md").read_text(encoding="utf-8")
        if (target != source or release["draft"] or release["prerelease"]
                or release["body"].strip() != notes.strip()):
            sys.exit(f"An existing GitHub release for {tag} conflicts with this request.")
        return "published"
    return "tagged" if target else "new"


if __name__ == "__main__":
    print(main(*sys.argv[1:]))
