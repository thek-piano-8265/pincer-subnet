"""Write docs/data.js for the demo page from the packaged example. Nothing on the page is typed in by hand."""
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import make_night_rota as rota  # noqa: E402
from pincer.check import check_certificate, check_solution  # noqa: E402
from pincer.model import Instance  # noqa: E402
from pincer.solvers import free_answer  # noqa: E402
from pincer.wire import unflatten  # noqa: E402

doc = json.loads(Path("examples/night_rota.answer.json").read_text())
inst = Instance.from_dict(doc["problem"])
x0, cert0 = free_answer(inst)
skill, pay, off = rota.build()
data = {
    **doc, "nurses": rota.NURSES, "nights": rota.NIGHTS, "skill": skill, "pay": pay, "off": sorted(off),
    "need": [rota.NEED_HEADS, rota.NEED_POINTS, rota.MAX_EACH],
    "free": [check_solution(inst, x0), check_certificate(inst, cert0)],
    "final": [check_solution(inst, doc["solution"]), check_certificate(inst, unflatten(doc["proof"]))],
}
Path("docs/data.js").write_text("window.ROTA=" + json.dumps(data, separators=(",", ":")) + ";\n")
print({k: data[k] for k in ("free", "final", "need")})
