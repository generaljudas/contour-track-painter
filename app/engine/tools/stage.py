# SPDX-License-Identifier: GPL-3.0-or-later
import json,os,tempfile
from pathlib import Path
from host import ROOT,LOCAL

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
        json.dump(data,f,separators=(',',':'),allow_nan=False)
    os.replace(f.name,path)
