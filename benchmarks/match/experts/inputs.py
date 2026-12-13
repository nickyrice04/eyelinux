#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Hash the shared test inputs and expand the local Metal source."""
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent/'eyelinux/vulkan'


def digest():
    h=hashlib.sha256()
    for p in (BASE/'layout.h',BASE/'reference.h',BASE/'expert.comp',HERE/'kernel.metal',HERE/'runner.c'):
        h.update(p.name.encode()+b'\0'+p.read_bytes())
    return h.hexdigest()


def header(out):
    source=(HERE/'kernel.metal').read_text().replace('#include "layout.h"',(BASE/'layout.h').read_text())
    (out/'source.h').write_text('#define EXPERT_FIXTURE "'+digest()+'"\n'+
                               '#define EXPERT_SOURCE @'+json.dumps(source)+'\n')


def offline(out):
    sys.path.insert(0,str(BASE))
    import shaders
    for name in ('layout.h','expert.comp'):
        shaders.checked(BASE/name,shaders.SOURCES['benchmarks/eyelinux/vulkan/'+name])
    for name in ('basic.spv','subgroup.spv'):
        p=out/name
        data=shaders.checked(shaders.ROOT/'build/astra-lab'/name,shaders.MODULES[name])
        if p.exists():
            shaders.checked(p,shaders.MODULES[name])
        else:
            with p.open('xb') as dst:
                dst.write(data)


if __name__=='__main__':
    action,folder=sys.argv[1:]
    {'header':header,'offline':offline}[action](Path(folder))
