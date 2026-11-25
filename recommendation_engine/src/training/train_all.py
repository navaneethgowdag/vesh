#!/usr/bin/env python3
"""Train all three TailorBird rankers."""
import subprocess, sys
for kind in ('outfit','product','complement'):
    subprocess.run([sys.executable,'src/training/train_ranker.py','--kind',kind],check=True)
