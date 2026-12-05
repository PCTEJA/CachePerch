"""Rebuild the upstream deterministic dense test GGUF. Requires NumPy for fixture creation."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

source=Path(__file__).resolve().parents[1]/"upstream/colibri/c"
sys.path.insert(0,str(source/"tests"))
import basalt_fixture

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    if args.output.exists(): parser.error("Choose a new output path.")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        pack=Path(directory)/"tiny.basalt"
        basalt_fixture.write_pack(pack)
        subprocess.run([sys.executable,str(source/"tools/convert_basalt_to_gguf.py"),str(pack),
                        str(args.output)],check=True)
