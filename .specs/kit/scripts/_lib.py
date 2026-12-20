"""The kit scripts' shared plumbing: one subprocess runner, git, gh and the strict PR read. Python 3.8+, stdlib."""
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)

REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")


class Fail(Exception):
    pass


def run(cmd, ok=(0,), stdin=None, env=None, timeout=120):
    """(returncode, stripped stdout) of cmd; Fail on a start failure, a timeout or a return code outside ok."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=stdin,
                           stdin=None if stdin is not None else subprocess.DEVNULL,
                           env=dict(os.environ, **env) if env else None)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("%s failed: %s" % (cmd[0], e))
    if r.returncode not in ok:
        raise Fail("%s exited %d: %s" % (" ".join(cmd[:3]), r.returncode, r.stderr.strip()[-300:]))
    return r.returncode, r.stdout.strip()


def git(*args, **kw):
    return run(["git", *args], **kw)


def gh_json(path):
    """The JSON of `gh api PATH`."""
    try:
        return json.loads(run(["gh", "api", path])[1])
    except ValueError as e:
        raise Fail("unexpected gh output for %s: %s" % (path, e))


def pr_facts(repo, pr):
    """The PR's state, merged, draft, base, head ref, head sha, head repo (None when gone) and body, from one REST read."""
    try:
        v = gh_json("repos/%s/pulls/%d" % (repo, pr))
        h = v["head"]
        f = {"state": v["state"], "merged": v["merged"] is True, "draft": v["draft"] is True, "base": v["base"]["ref"],
             "ref": h["ref"], "sha": h["sha"], "repo": (h["repo"] or {}).get("full_name"), "body": v["body"] or ""}
    except (KeyError, TypeError, AttributeError) as e:
        raise Fail("unexpected gh output for #%d: no %s" % (pr, e))
    if not (re.fullmatch(r"[0-9a-f]{40}", str(f["sha"])) and isinstance(f["body"], str)
            and all(isinstance(f[k], str) and f[k] for k in ("state", "base", "ref"))):
        raise Fail("unexpected gh output for #%d: no head sha, state, base, head ref or string body" % pr)
    return f
