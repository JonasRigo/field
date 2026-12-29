#!/bin/bash
set -euo pipefail
umask 077
cd /work/app
v=/opt/field-venv/bin/python
"$v" -m pip install --only-binary=:all: onnxruntime==1.32.0 tokenizers==0.22.2
"$v" - <<'PY'
import subprocess,tempfile
from pathlib import Path
from field.research import DIRECTORY,verify,FILES,Encoder
base='https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9/'
if not DIRECTORY.exists():
    with tempfile.TemporaryDirectory(dir=DIRECTORY.parent) as tmp:
        target=Path(tmp)/'model'
        target.mkdir()
        for name in FILES:
            url=base+('onnx/' if name.endswith('.onnx') else '')+name
            subprocess.run(['curl','--proto','=https','--retry','2','-fsSL',url,'-o',str(target/name)],check=True)
        verify(target)
        assert len(Encoder(target).encode("test"))==384*4
        target.rename(DIRECTORY)
verify(DIRECTORY)
print("Local MiniLM ready",DIRECTORY)
PY
