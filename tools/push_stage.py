"""Publish one reviewed commit to the chosen integration branch and verify the remote SHA."""
import argparse
import json
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("revision", help="Reviewed local stage ref or full commit ID")
    ap.add_argument("--remote", required=True, help="Configured destination remote name")
    ap.add_argument("--branch", default="cacheperch/resident-cpu")
    a = ap.parse_args()
    if a.remote not in git("remote").splitlines():
        ap.error("Specify a configured remote name.")
    if not a.branch.startswith("cacheperch/"):
        ap.error("Specify a cacheperch/ integration branch.")
    git("check-ref-format", "--branch", a.branch)
    ref = "refs/heads/" + a.branch
    sha = git("rev-parse", "--verify", "--end-of-options", a.revision + "^{commit}")
    def tip():
        # Resolve the PUSH URL so a configuration with separate fetch/push
        # destinations cannot verify the wrong repository. Never print the URL.
        urls = git("remote", "get-url", "--push", "--all", a.remote).splitlines()
        if len(urls) != 1:
            raise ValueError("Configure exactly one push destination.")
        output = git("ls-remote", "--refs", urls[0], ref)
        return output.split()[0] if output else None
    previous = tip()
    if previous != sha:
        if previous and subprocess.run(["git", "merge-base", "--is-ancestor", sha, previous],
                                      stderr=subprocess.DEVNULL).returncode == 0:
            print(json.dumps(dict(stage=sha, branch=a.branch, remote_tip=previous, status="already_in_history")))
            return
        subprocess.run(["git", "push", "--no-follow-tags", a.remote, sha + ":" + ref], check=True)
    observed = tip()
    if observed != sha:
        raise RuntimeError("Remote tip changed. Fetch and reconcile before advancing.")
    print(json.dumps(dict(stage=sha, branch=a.branch, previous=previous, remote_tip=observed, status="verified")))


if __name__ == "__main__":
    main()
