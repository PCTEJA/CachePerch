"""Exercise the production Linux parser with an isolated proc/mount tree on any OS."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI, PROBE = map(Path, sys.argv[1:3])
del sys.argv[1:3]
GIB = 1 << 30


class Cli(unittest.TestCase):
    args = ["--weights-mib","1024","--kv-mib","32","--scratch-mib","64",
            "--gateway-mib","0","--reserve-mib","256"]

    def test_real_probe(self):
        p = subprocess.run([CLI, *self.args], capture_output=True, text=True)
        data = json.loads(p.stdout)
        self.assertEqual(p.returncode, {"estimated_fit": 0, "insufficient": 2, "uncertain": 3}[data["status"]])
        self.assertEqual(data["required_bytes"], 1376 * 1048576)

    def test_malformed_and_duplicate_budgets(self):
        for bad in ("-1", "+1", "1.5", "0", str(2**64), "2GB"):
            args = self.args.copy()
            args[1] = bad
            with self.subTest(bad=bad):
                self.assertEqual(subprocess.run([CLI,*args],capture_output=True).returncode,64)
        args = self.args.copy()
        args[2] = args[0]
        self.assertEqual(subprocess.run([CLI,*args],capture_output=True).returncode,64)


class Groups(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.proc = self.root/"proc"
        (self.proc/"self").mkdir(parents=True)
        self.file("proc/meminfo","MemTotal: 16777216 kB\nMemAvailable: 8388608 kB\n")
        self.file("proc/self/cgroup","0::/team/job\n")
        self.file("proc/self/mountinfo",r"22 1 0:3 / /cg\040ram rw - cgroup2 none rw"+"\n")
        (self.root/"cg ram/team/job").mkdir(parents=True)

    def file(self, name, text):
        (self.root/name).write_text(str(text), encoding="ascii")

    def limits(self, group, maximum, current):
        self.file(f"cg ram/{group}/memory.max", maximum)
        self.file(f"cg ram/{group}/memory.current", current)

    def probe(self):
        out = subprocess.check_output([PROBE,self.proc,self.root], text=True)
        return tuple(map(int,out.split()))

    def test_parent_limit_wins(self):
        self.limits("team",2*GIB,GIB)
        self.limits("team/job","max",3)
        self.assertEqual(self.probe(),(1,1,16*GIB,8*GIB,GIB))

    def test_available_not_installed(self):
        self.file("proc/meminfo","MemTotal: 16777216 kB\nMemAvailable: 1048576 kB\n")
        self.assertEqual(self.probe(),(1,1,16*GIB,GIB,GIB))

    def test_incomplete_current(self):
        self.file("cg ram/team/memory.max",GIB)
        self.assertEqual(self.probe(),(0,1,16*GIB,8*GIB,GIB))

    def test_overcommitted_group(self):
        self.limits("team/job",100,101)
        self.assertEqual(self.probe()[-1],0)

    def test_v1_hybrid(self):
        self.file("proc/self/cgroup","0::/team/job\n4:cpu,memory:/other\n")
        (self.root/"legacy/other").mkdir(parents=True)
        mounts=self.proc/"self/mountinfo"
        mounts.write_text(mounts.read_text()+"24 1 0:4 / /legacy rw - cgroup none rw,cpu,memory\n")
        for group in ("legacy","legacy/other"):
            self.file(group+"/memory.limit_in_bytes",3*GIB)
            self.file(group+"/memory.usage_in_bytes",2*GIB)
        self.assertEqual(self.probe(),(1,1,16*GIB,8*GIB,GIB))

    def test_hidden_ancestors(self):
        self.file("proc/self/mountinfo",r"22 1 0:3 /team /cg\040ram rw - cgroup2 none rw"+"\n")
        (self.root/"cg ram/job").mkdir()
        self.limits("job",100,40)
        self.assertEqual(self.probe(),(0,1,16*GIB,8*GIB,60))

    def test_unknown_host(self):
        self.file("proc/meminfo","MemTotal: 16777216 kB\n")
        self.limits("team",10,4)
        self.assertEqual(self.probe(),(1,0,16*GIB,0,6))

    def test_missing_group_directory(self):
        self.file("proc/self/cgroup","0::/vanished\n")
        self.assertEqual(self.probe()[0],0)

    def test_unreadable_or_invalid_membership(self):
        for data in ("", "bad\n", "0::/../hidden\n"):
            self.file("proc/self/cgroup",data)
            self.assertEqual(self.probe()[0],0)
        self.file("proc/self/cgroup","0::/team/job\n")
        (self.proc/"self/mountinfo").unlink()
        self.assertEqual(self.probe()[0],0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
