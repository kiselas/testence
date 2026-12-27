"""Direct text child cost on fresh documents, with no Playwright transport in the timer."""

import runpy
import sys
from pathlib import Path
from statistics import median, quantiles

from testence.engine.playwright_cdp import SELECTOR, PlaywrightCdpEngine


def probe(root):
    versions = [
        runpy.run_path(str(root / name))["SELECTOR"] for name in ("base.py", "v1.py", "direct.py")
    ]
    assert SELECTOR in versions and len(set(versions)) == 3
    engine = PlaywrightCdpEngine(headed=False, debug_port=0)
    try:
        engine.start()
        p = engine.native_page()
        for size in (2, 100):
            p.set_content("<output>Saved</output>" + "<div>Other</div>" * (size * 10))
            times = p.evaluate(
                """()=>{
                const versions=VERSIONS;
                const target=document.querySelector("output");
                const token='x"Saved"';
                const times=[[],[],[]];
                for(let j=-6;j<60;j++)for(let k=0;k<3;k++){
                    const i=(j+k+6)%3;
                    const v=versions[i];
                    const start=performance.now();
                    for(let n=0;n<250;n++)if(v.query(target,token)!==target)throw Error("absent");
                    if(j>=0)times[i].push(performance.now()-start);
                }
                return times;
            }""".replace("VERSIONS", "[" + ",".join(versions) + "]")
            )
            print(
                size,
                [
                    [
                        round(n, 3)
                        for n in (median(v), quantiles(v, n=20, method="inclusive")[-1], sum(v))
                    ]
                    for v in times
                ],
            )
    finally:
        engine.stop()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    probe(Path(sys.argv[1]))
