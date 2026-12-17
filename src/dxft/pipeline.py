"""The job runner. One folder per drawing, one JSON file per stage, so every
step is inspectable and any step can be re-run or hand-edited.

jobs/<id>/
  input.dxf|pdf      the drawing we work on
  input.dwg          the file as uploaded, when it came in as a DWG
  output.dwg         stage 6 again, converted back for the client
  job.json           settings + status
  inventory.json     stage 1
  segments.json      stage 2 (unique strings with markers)
  translations.json  stage 3 (model output, marker-checked)
  fit.json           stage 4
  review.json        stage 5: what the human approved (id -> text); edits win
  output.dxf|pdf     stage 6
  report.md          stage 7
"""
from __future__ import annotations

import gc
import json
import os
import shutil
import threading
import re
import time
import uuid
from dataclasses import asdict
from pathlib import Path

from . import inventory as inv
from . import prepare as prep
from . import translate as tr
from . import fit as fitmod
from . import patch as pt
from . import pdfdoc
from . import dwg as dwgfmt

JOBS = Path("jobs")


def peak_mb() -> int:
    """The most memory this process has held, in MB.

    A whole-process high-water mark, not a per-stage one: it only ever goes
    up. That is the number worth having, because the failure it explains is
    the machine running out of room, and what matters there is the worst
    moment rather than the current one.
    """
    import resource
    import sys
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # ru_maxrss is kilobytes on Linux and bytes on macOS. The server is Linux
    # and the laptop is not, so a figure that is wrong by 1024 on one of them
    # is worse than no figure at all.
    return round(r / (1024 * 1024)) if sys.platform == "darwin" else round(r / 1024)


def _cpu_limit() -> float | None:
    """CPUs this container may actually use, not the host's.

    os.cpu_count() inside a container reports the whole machine -- it would
    have said eight on a service entitled to one. A number that is wrong by
    eight times is worse than no number, because it is believed.
    """
    try:
        with open("/sys/fs/cgroup/cpu.max") as fh:
            quota, period = fh.read().split()
        return None if quota == "max" else round(int(quota) / int(period), 2)
    except Exception:
        return os.cpu_count()


def machine() -> dict:
    """What the app is running on: RAM, CPUs, and what it has used.

    Here so that "why is the server slower than a laptop" is answerable by
    looking, rather than by reading a billing page. A 142 MB drawing needs
    about 1.1 GB to patch; on a 2 GB machine that fits only while nothing
    else does, which is how the same drawing took ten minutes once and an
    hour the next time.
    """
    out: dict = {"cpus": _cpu_limit(), "peak_mb": peak_mb()}
    try:
        # cgroup v2, which is what a container's real limit is set through.
        # os.sysconf would report the host's memory, not this container's.
        with open("/sys/fs/cgroup/memory.max") as fh:
            v = fh.read().strip()
        out["ram_mb"] = None if v == "max" else round(int(v) / (1024 * 1024))
    except Exception:
        try:
            out["ram_mb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024 * 1024))
        except Exception:
            out["ram_mb"] = None
    return out


def pricing() -> dict:
    """USD per million tokens per model + JPY rate, from workspaces/pricing.json."""
    import os
    root = Path(os.environ.get("DXFT_WORKSPACES", Path(__file__).resolve().parents[2] / "workspaces"))
    p = root / "pricing.json"
    try:
        return _r(p)
    except Exception:
        return {"jpy_per_usd": 150, "usd_per_million": {"default": {"input": 5, "output": 25, "cache_read": 0.5, "cache_write": 6.25}}}


def cost_usd(entry: dict, prices: dict) -> float:
    table = prices.get("usd_per_million", {})
    rate = table.get(entry.get("model"), table.get("default", {}))
    return sum(float(entry.get(k, 0) or 0) / 1e6 * float(rate.get(k, 0)) for k in ("input", "output", "cache_read", "cache_write"))


class Memory:
    """Exact-match translation memory per language pair: every approved
    translation is remembered, and the next sheet of the same set reuses it
    without asking the model. Title blocks, legends and repeated labels come
    out identical on every sheet, and cost nothing."""

    def __init__(self, root: Path, source: str, target: str):
        self.path = root / "_memory" / f"{source}-{target}.json"
        # seed shipped with the code (workspaces/memory), then what this server learned on top
        import os
        seed = Path(os.environ.get("DXFT_WORKSPACES", Path(__file__).resolve().parents[2] / "workspaces")) / "memory" / f"{source}-{target}.json"
        self.data: dict[str, str] = {}
        if seed.exists():
            try:
                self.data.update(_r(seed))
            except Exception:
                pass
        if self.path.exists():
            self.data.update(_r(self.path))

    def get(self, source_text: str) -> str | None:
        return self.data.get(source_text)

    def learn(self, pairs: dict[str, str]) -> int:
        n = 0
        for k, v in pairs.items():
            if v.strip() and self.data.get(k) != v:
                self.data[k] = v
                n += 1
        if not n:
            return 0
        # The memory is shared, and two people can be storing at once. Writing
        # back what was read a moment ago would drop whatever the other one
        # saved in between, without a word. Read it again here, under the lock,
        # and add to that.
        with _MEMORY_LOCK:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            latest: dict[str, str] = {}
            if self.path.exists():
                try:
                    latest.update(_r(self.path))
                except Exception:
                    pass
            latest.update({k: v for k, v in pairs.items() if v.strip()})
            _w(self.path, latest)
            self.data.update(latest)
        return n


_MEMORY_LOCK = threading.Lock()


def _w(path: Path, data) -> None:
    """Write whole or not at all: a half-written file is worse than an old one,
    and these are read by the next stage and by the other person's job."""
    tmp = path.with_name(path.name + f".{os.getpid()}.part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _r(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _maybe(path: Path):
    """The file's contents, or nothing, for the stages that may not have run.

    Used only where absence is ordinary: a job whose reading was interrupted
    has no segments and no translations. Everywhere else _r still raises,
    because a missing file there is a fault worth hearing about rather than an
    empty table to puzzle over.
    """
    if not path.exists():
        return {}
    try:
        return _r(path)
    except Exception:
        return {}


def _to_check(rows: list[dict], overflow: list[str], flags: dict | None = None) -> dict[str, dict[str, list[str]]]:
    """place -> what is worth a look there -> the strings themselves.

    A count tells someone there is a problem; the string tells them what to
    look for. Both, per page, so the list can be read straight off the paper
    without opening the job.
    """
    over = set(overflow)
    todo: dict[str, dict[str, list[str]]] = {}
    # A reviewer who has looked at the sheet knows things no measurement does.
    # Their flag sits beside the measured ones and reads as what it is.
    for place, note in (flags or {}).items():
        todo.setdefault(place, {}).setdefault("flagged by the reviewer", []).append(str(note).strip() or "no note given")
    for r in rows:
        kinds = []
        if r["id"] in over:
            kinds.append("wider than the space")
        if not r["approved"]:
            kinds.append("not approved, so left in the original language")
        elif not r["ok"]:
            kinds.append("the model was unsure")
        if not kinds:
            continue
        shown = (r["display"] or r["source"]).strip().replace("\n", " ")[:40]
        for place in (r["places"] or ["somewhere not recorded"]):
            for k in kinds:
                todo.setdefault(place, {}).setdefault(k, []).append(shown)
    return todo


def _place_order(p: str):
    bits = p.split()
    return (0, int(bits[1])) if p.startswith("page ") and len(bits) > 1 and bits[1].isdigit() else (1, 0)


PAGE_HANDLE = re.compile(r"^p(\d+):")


def _places(seg: dict) -> list[str]:
    """Where this segment's instances sit, nearest-first by page number.

    Jobs prepared before this was recorded have no places on them. A PDF
    handle carries its page ("p19:34"), so those are read back from the
    handles rather than making anyone translate the file again; a DXF job
    older than this shows nothing, and a re-read fills it in.
    """
    got = [p for p in (seg.get("places") or []) if p]
    if not got:
        got = [f"page {m.group(1)}" for h in seg.get("handles", [])
               for m in (PAGE_HANDLE.match(h),) if m]
    uniq = sorted(set(got), key=lambda t: (int(t.split()[1]) if t.startswith("page ") and t.split()[1].isdigit() else 1 << 30, t))
    return uniq


class Job:
    def __init__(self, job_id: str, root: Path = JOBS):
        self.id = job_id
        self.dir = root / job_id
        self.dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def create(cls, dxf_path: str, source: str, target: str, name: str = "", root: Path = JOBS,
               client: str = "", project: str = "") -> "Job":
        job = cls(time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6], root)
        low = (name or dxf_path).lower()
        src_fmt = "pdf" if low.endswith(".pdf") else "dwg" if low.endswith(".dwg") else "dxf"
        extra: dict = {}
        if src_fmt == "dwg":
            # A DWG is kept exactly as it arrived and converted later, when
            # the drawing is read. Converting here would do it inside the
            # upload request, and it costs as much time and as much memory as
            # reading the drawing does -- on a large set, minutes and a
            # gigabyte, with the browser waiting and nothing serialising it.
            # Refuse now, though, while there is still somebody to tell.
            if not dwgfmt.available():
                raise RuntimeError(dwgfmt.NO_CONVERTER)
            release = dwgfmt.release(dxf_path)
            if release is None:
                # Named .dwg but does not say which release wrote it. A real
                # DWG always does, in its first six bytes.
                raise RuntimeError(f"{name or Path(dxf_path).name} is not a DWG file")
            extra = {"src_fmt": "dwg", "dwg_release": release}
        uploaded = job.dir / f"input.{src_fmt}"
        shutil.copy(dxf_path, uploaded)
        fmt = "dxf" if src_fmt == "dwg" else src_fmt
        # How big it is, so the app can say how long this will take instead of
        # telling everyone "a few minutes". On a 179 MB drawing that was wrong
        # by a factor of ten and made a perfectly normal run look broken.
        # For a DWG this is the uploaded size for now, and is replaced with
        # the converted DXF's size once there is one: the DXF is several times
        # larger and it is the file every stage after this actually works on,
        # so estimating from the DWG would make the same mistake again.
        size_mb = round(uploaded.stat().st_size / 1e6, 1)
        job.meta = {"id": job.id, "name": name or Path(dxf_path).name, "source": source, "target": target, "fmt": fmt,
                    "client": client.strip() or "Unfiled", "project": project.strip() or "General",
                    "size_mb": size_mb, **extra,
                    "status": "created", "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "stages": {}}
        job.save_meta()
        return job

    @property
    def meta(self) -> dict:
        return _r(self.dir / "job.json")

    @meta.setter
    def meta(self, v: dict) -> None:
        self._meta = v

    def save_meta(self) -> None:
        _w(self.dir / "job.json", self._meta)

    @property
    def fmt(self) -> str:
        return self._meta.get("fmt", "dxf") if hasattr(self, "_meta") else self.meta.get("fmt", "dxf")

    @property
    def input_path(self) -> Path:
        return self.dir / f"input.{self.fmt}"

    @property
    def output_path(self) -> Path:
        return self.dir / f"output.{self.fmt}"

    @property
    def src_fmt(self) -> str:
        """The format as uploaded. "dwg" when we converted it to get a DXF."""
        m = self._meta if hasattr(self, "_meta") else self.meta
        return m.get("src_fmt") or m.get("fmt", "dxf")

    @property
    def source_path(self) -> Path:
        """The file as it was uploaded, which for a DWG is not what we read."""
        return self.dir / f"input.{self.src_fmt}"

    @property
    def dwg_path(self) -> Path:
        """The translated drawing converted back to DWG."""
        return self.dir / "output.dwg"

    def _stage_start(self) -> None:
        self._t0 = time.monotonic()

    def _stage_done(self, name: str, **info) -> None:
        m = self.meta
        # How long the stage took, and how much memory the process had taken at
        # its worst. Both are here because an hour-long patch on a 142 MB
        # drawing could not be told apart from a broken one: the job knew only
        # that it had started. A stage that is slow because the machine is out
        # of room shows as a peak near the machine's limit, which is the one
        # thing that distinguishes it from a stage that is slow for any other
        # reason.
        took = round(time.monotonic() - self._t0, 1) if getattr(self, "_t0", None) else None
        m["stages"][name] = {"done_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                             "seconds": took, "peak_mb": peak_mb(), **info}
        m["status"] = name
        self._meta = m
        self.save_meta()

    # ── stages ──
    def _read_dwg(self, on_progress=None) -> dict:
        """Turn an uploaded DWG into the DXF everything else works on.

        Done here, as the first half of reading the drawing, because this is
        the stage that is already queued one at a time: converting and reading
        a large set each cost about a gigabyte, and two at once is more than
        the server has. Skipped when the DXF is already there, so re-reading a
        drawing after an update does not convert it again.
        """
        if self.src_fmt != "dwg" or self.input_path.exists():
            return {}
        if on_progress:
            on_progress(0, 0, "converting")
        t0 = time.monotonic()
        dwgfmt.to_dxf(self.source_path, self.input_path)
        dxf_mb = round(self.input_path.stat().st_size / 1e6, 1)
        m = self.meta
        m["upload_mb"], m["size_mb"] = m.get("size_mb"), dxf_mb
        self._meta = m
        self.save_meta()
        return {"converted_from": f"DWG ({self.meta.get('dwg_release')})",
                "convert_seconds": round(time.monotonic() - t0, 1), "dxf_mb": dxf_mb}

    def inventory(self, on_progress=None) -> dict:
        self._stage_start()
        converted = self._read_dwg(on_progress)
        if self.fmt == "pdf":
            doc = pdfdoc.open_pdf(str(self.input_path))
            items, walls, geo = pdfdoc.inventory(doc)
            summ = inv.summary(items)
            summ["pages"] = len(doc)
            _w(self.dir / "inventory.json", {"summary": summ, "audit_errors": 0, "version": "pdf",
                                              "items": [it.to_dict() for it in items], "walls": walls, "pdf_geo": geo})
            self._stage_done("inventory", **summ)
            return summ
        doc, audit_errors = inv.load(str(self.input_path))
        items = inv.inventory(doc)
        summ = inv.summary(items)
        walls = inv.walls(doc)
        floors = inv.floors(doc)
        frames = inv.sheet_frames(doc)
        links = inv.linked_files(doc)
        layouts = inv.paper_layouts(doc)
        summ["links"] = links
        summ["layouts"] = len(layouts)
        summ["unreachable"] = inv.unreachable_text(doc)
        summ["uncollected"] = inv.uncollected_text(doc)
        _w(self.dir / "inventory.json", {"summary": summ, "audit_errors": audit_errors, "version": doc.dxfversion,
                                          "items": [it.to_dict() for it in items], "walls": walls,
                                          "floors": floors, "frames": frames, "links": links,
                                          "layouts": layouts, "measure": pt.measure_doc(doc)})
        self._stage_done("inventory", **summ, **converted)
        return summ

    def _measure_font(self) -> None:
        """Widths are measured with the font the output is written in."""
        from . import layout
        if self.fmt == "pdf":
            try:
                import pymupdf_fonts
                layout.set_measure_font(pymupdf_fonts.fontbuffers["notos"], "NotoSans")
                return
            except Exception:
                pass
        layout.set_measure_font()

    def prepare(self) -> dict:
        self._stage_start()
        self._measure_font()
        data = _r(self.dir / "inventory.json")
        items = [inv.TextItem(**d) for d in data["items"]]
        source = self.meta["source"]
        langs = {source} if source != "auto" else {"ru", "ja"} if self.meta["target"] == "en" else {"ru", "en"}
        segments, handle_map, skipped = prep.prepare(items, langs, data.get("walls", {}), data.get("floors", {}))
        _w(self.dir / "segments.json", {"segments": [s.to_dict() for s in segments], "handle_map": handle_map, "skipped": skipped})
        info = {"segments": len(segments), "entities": len(handle_map), "skipped": len(skipped),
                "paragraphs": sum(1 for s in segments if s.lines > 1)}
        # Nothing to translate, in a drawing plainly full of text, is almost
        # always the source language set to the wrong one. Every stage then
        # succeeds: nothing is prepared, nothing is translated, nothing is
        # patched, and verify reports geometry unchanged because it is. The
        # drawing comes back untouched with no error anywhere, which looks
        # exactly like the app not working and is impossible to act on. Say it
        # here, where it is still cheap to put right.
        if not segments and items:
            from collections import Counter
            found = Counter(i.lang for i in items if i.lang and i.lang != "none")
            other = [(n, lg) for lg, n in found.items() if lg not in langs]
            if other:
                n, lang = max(other)
                src_name = tr.LANG_NAME.get(source, source)
                info["nothing_to_translate"] = (
                    f"This job is set to translate from {src_name}, and the drawing holds no "
                    f"{src_name} text. It holds {n} pieces of {tr.LANG_NAME.get(lang, lang)}. "
                    f"Make a new job with the source language set to {tr.LANG_NAME.get(lang, lang)}. "
                    f"Nothing has been charged.")
        self._stage_done("prepare", **info)
        return info

    def translate(self, mode: str = "claude", model: str | None = None, on_progress=None) -> dict:
        self._stage_start()
        self._measure_font()
        data = _r(self.dir / "segments.json")
        segments = [prep.Segment(**s) for s in data["segments"]]
        meta = self.meta
        source = meta["source"] if meta["source"] != "auto" else (segments[0].lang if segments else "ru")
        translator = tr.get_translator(mode, model)
        memory = Memory(self.dir.parent, source, meta["target"])
        remembered = [tr.Translation(s.id, memory.get(s.source), note="; ".join(n for n in ("from memory", tr._name_note(source, s.source)) if n))
                      for s in segments if memory.get(s.source)]
        seen = {t.id for t in remembered}
        # Strings found in the memory are done before the first call is made,
        # so they count towards the total from the start rather than making
        # the first batch look like a huge leap.
        total = len(segments)
        if on_progress:
            on_progress(len(remembered), total, "translate")
        todo = [s for s in segments if s.id not in seen]
        relay = (lambda done, _n: on_progress(len(remembered) + done, total, "translate")) if on_progress else None
        fresh = translator.translate(todo, source, meta["target"], on_progress=relay) if todo else []
        by_id = {t.id: t for t in remembered + fresh}
        results = [by_id[s.id] for s in segments if s.id in by_id]
        _w(self.dir / "translations.json", {"mode": mode, "model": getattr(translator, "model", mode), "usage": translator.usage,
                                            "from_memory": len(remembered), "translations": [asdict(t) for t in results]})
        if mode != "mock":
            m = self.meta
            m.setdefault("usage_log", []).append({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": getattr(translator, "model", mode),
                                                  "segments": len(segments) - len(remembered), **translator.usage})
            self._meta = m
            self.save_meta()
        fits = fitmod.assess(segments, results, meta["target"])
        # Strings that only fit by being squeezed -- overflowing the space, or
        # condensed well below normal letter widths -- get a second attempt:
        # ask for tighter wording within the exact budget, then measure again.
        # Shorter English reads better on a drawing than narrow English.
        over = {f.id for f in fits if f.flag in ("overflow", "tight")}
        shortened = 0
        if over and mode != "mock":
            seg_by_id = {s.id: s for s in segments}
            budgets = {}
            for f in fits:
                if f.id in over:
                    s = seg_by_id[f.id]
                    room = min(c for c in s.caps if c > 0) * s.lines if any(c > 0 for c in s.caps) else 0
                    budgets[f.id] = max(4, int(room / 0.6 * 0.95)) if room else 0
            budgets = {k: v for k, v in budgets.items() if v}
            # The bar reached the end of the strings a moment ago, but the work
            # has not: what did not fit goes back for tighter wording, and that
            # is another call or two. Saying so beats sitting at 100%.
            if on_progress and budgets:
                on_progress(len(budgets), len(budgets), "shortening")
            by_id = {t.id: t for t in results}
            new_text = tr.shorten(translator, [seg_by_id[i] for i in budgets], {i: by_id[i].target for i in budgets}, budgets, source, meta["target"])
            for sid, text in new_text.items():
                by_id[sid].target = text
                by_id[sid].note = (by_id[sid].note + "; " if by_id[sid].note else "") + "shortened to fit"
                shortened += 1
            if shortened:
                _w(self.dir / "translations.json", {"mode": mode, "model": getattr(translator, "model", mode), "usage": translator.usage,
                                                    "from_memory": len(remembered), "translations": [asdict(t) for t in results]})
                fits = fitmod.assess(segments, results, meta["target"])
        _w(self.dir / "fit.json", [asdict(f) for f in fits])
        info = {"translated": sum(1 for t in results if t.ok), "from_memory": len(remembered), "shortened_to_fit": shortened,
                "needs_attention": sum(1 for t in results if not t.ok),
                "flagged": {k: sum(1 for f in fits if f.flag == k) for k in ("long", "tight", "overflow")}, "usage": translator.usage}
        self._stage_done("translate", **info)
        return info

    def review_table(self) -> list[dict]:
        """What the reviewer sees: one row per unique segment.

        A job whose reading was interrupted has none of these files yet, and
        this used to raise rather than return nothing. The page then failed to
        open it at all, so the half-made job could not even be selected, let
        alone deleted -- the one thing anybody wanted to do with it.
        """
        segs = _maybe(self.dir / "segments.json").get("segments") or []
        trans = {t["id"]: t for t in (_maybe(self.dir / "translations.json").get("translations") or [])}
        fits = {f["id"]: f for f in (_maybe(self.dir / "fit.json") or [])}
        review = _maybe(self.dir / "review.json")
        rows = []
        for s in segs:
            where = _places(s)
            t = trans.get(s["id"], {})
            f = fits.get(s["id"], {})
            r = review.get(s["id"], {})
            target = r.get("text", t.get("target", ""))
            rows.append({
                "id": s["id"], "source": s["plain"], "source_marked": s["source"], "lang": s["lang"],
                "target": target, "display": prep.MARK_RE.sub("", target), "has_codes": bool(s.get("codes")),
                "model_target": t.get("target", ""),
                "ok": t.get("ok", False), "note": t.get("note", ""), "count": len(s["handles"]), "kinds": sorted(set(s["kinds"])),
                "context": s["context"], "vertical": s["vertical"], "lines": s.get("lines", 1), "cap_em": f.get("cap_em", 0),
                "fit": f.get("flag", ""), "ratio": f.get("ratio", 1.0), "width_factor": r.get("width_factor", f.get("suggested_width_factor", 1.0)),
                "width_override": "width_factor" in r,
                "approved": r.get("approved", False), "edited": "text" in r,
                "places": where, "place": ", ".join(where[:3]) + ("…" if len(where) > 3 else ""),
            })
        return rows

    def set_review(self, seg_id: str, text: str | None = None, approved: bool | None = None, width_factor: float | None = None,
                   revert: bool = False) -> None:
        p = self.dir / "review.json"
        review = _r(p) if p.exists() else {}
        entry = review.get(seg_id, {})
        if revert:
            entry.pop("text", None)
        if text is not None:
            entry["text"] = text
        if approved is not None:
            entry["approved"] = approved
        if width_factor is not None:
            entry["width_factor"] = width_factor
        review[seg_id] = entry
        _w(p, review)

    def approve_all_ok(self) -> int:
        """Approve every segment the model translated cleanly (a reviewer can still edit later).
        Width factors are computed at patch time unless a reviewer sets one."""
        n = 0
        for row in self.review_table():
            if row["ok"] and not row["approved"]:
                self.set_review(row["id"], approved=True)
                n += 1
        return n

    def remember(self) -> int:
        """Store this job's approved translations in the memory for the language
        pair. Call it after review, so only checked translations are reused."""
        m = self.meta
        if m["source"] == "auto" or _r(self.dir / "translations.json").get("mode") == "mock":
            return 0
        rows = self.review_table()
        n = Memory(self.dir.parent, m["source"], m["target"]).learn(
            {r["source_marked"]: r["target"] for r in rows if r["approved"] and r["target"].strip()})
        # Noted on the job, so deleting it can say whether the work would
        # really be lost or is already safe in the memory.
        m["remembered_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._meta = m
        self.save_meta()
        return n

    def patch(self, only_approved: bool = True, learn: bool = False) -> dict:
        self._stage_start()
        self._measure_font()
        inv_data = _r(self.dir / "inventory.json")
        items = [inv.TextItem(**d) for d in inv_data["items"]]
        segments = [prep.Segment(**s) for s in _r(self.dir / "segments.json")["segments"]]
        rows = self.review_table()
        approved = {r["id"]: r["target"] for r in rows if (r["approved"] or not only_approved) and r["target"].strip()}
        if learn:
            self.remember()
        wfs = {r["id"]: float(r["width_factor"]) for r in rows if r["id"] in approved and r["width_override"]}
        if self.fmt == "pdf":
            doc = pdfdoc.open_pdf(str(self.input_path))
            n_before, h_before = pdfdoc.fingerprint(doc)
            res = pdfdoc.apply(doc, inv_data.get("pdf_geo", {}), segments, approved, self.meta["target"], wfs)
            out = self.output_path
            doc.save(str(out), garbage=3, deflate=True)
            doc2 = pdfdoc.open_pdf(str(out))
            n_after, h_after = pdfdoc.fingerprint(doc2)
            problems = []
            if n_before != n_after:
                problems.append(f"line-art count changed: {n_before} -> {n_after}")
            elif h_before != h_after:
                problems.append("line-art fingerprint changed")
            ver = pt.Verification(ok=not problems, entities_before=n_before, entities_after=n_after, geometry_before=h_before[:12],
                                  geometry_after=h_after[:12], text_before=len(items), text_after=len(items), problems=problems)
        else:
            doc, _ = inv.load(str(self.input_path))
            res = pt.apply(doc, items, segments, approved, self.meta["target"], wfs)
            out = self.output_path
            pt.save(doc, str(out))
            encoding = doc.output_encoding
            # Let the patched drawing go before verifying. It is on disk by
            # now, and verify opens files of its own: holding this one as
            # well put three copies of a large set in memory at once, which
            # is how a two-minute check became forty-four minutes on a
            # machine that had room for two.
            del doc
            gc.collect()
            # The input's numbers were taken at stage 1 and have not changed
            # since, so verify opens the output only. One pass of four off the
            # stage, and the pass dropped is the one that re-read a 142 MB file
            # to work out something already written down.
            ver = pt.verify(str(self.input_path), str(out), added_text=res.added_lines,
                            before=inv_data.get("measure"))
            # After verify, which compares layer names with the input's.
            for old, new in pt.legal_layer_names(str(out), encoding).items():
                res.style_changes.append(f"Layer renamed so AutoCAD opens the file: '{old}' -> '{new}'")
        # Back to DWG before the report is written, so the report can say
        # whether it worked. Done here rather than on download: the file can
        # take minutes, and a download request is the wrong place to wait.
        out_dwg = self._write_dwg() if self.src_fmt == "dwg" else {}
        report = self._report(res, ver, rows, out_dwg)
        (self.dir / "report.md").write_text(report, encoding="utf-8")
        info = {"patched": res.patched, "skipped": len(res.skipped), "narrowed": res.width_factors, "overflow": len(res.overflow),
                "added_lines": res.added_lines, "ascii_forms": res.widened_forms,
                "boxes_pulled_in": res.boxed,
                "style_changes": res.style_changes, "inline_fonts": res.inline_fonts,
                "proxies_cleared": res.proxies_cleared,
                "verified": ver.ok, "problems": ver.problems, **out_dwg}
        # A fresh output makes any copy somebody already took out of date, so
        # the job stops counting as collected and shows as live again.
        m = self.meta
        m.pop("downloaded_at", None)
        self._meta = m
        self._stage_done("patch", **info)
        return info

    def _write_dwg(self) -> dict:
        """Convert the finished DXF back to DWG, at the release it arrived as.

        A failure here must not lose the translation. The DXF is written and
        verified by the time this runs, so the error is recorded and staff can
        take the DXF: a drawing in the right language that needs converting by
        hand beats a stage that threw everything away at the last step.
        """
        t0 = time.monotonic()
        try:
            dwgfmt.to_dwg(self.output_path, self.dwg_path, self.meta.get("dwg_release"))
        except Exception as ex:
            self.dwg_path.unlink(missing_ok=True)
            return {"dwg_written": False, "dwg_error": str(ex)[:300]}
        return {"dwg_written": True, "dwg_seconds": round(time.monotonic() - t0, 1),
                "dwg_mb": round(self.dwg_path.stat().st_size / 1e6, 1)}

    def notes_by_page(self) -> tuple[dict[int, list[str]], list[str]]:
        """What to put in the handed-over PDF: notes per page, and the summary
        sheet. Same rule the page list and the report use, so the three agree."""
        rows = self.review_table()
        over = [r["id"] for r in rows if r["fit"] == "overflow"]
        todo = _to_check(rows, over, self.meta.get("flags") or {})
        notes: dict[int, list[str]] = {}
        summary = [f"{self.meta['name']} — pages to look at", "",
                   "Everything is written into the drawing. These are the places worth a",
                   "glance before this goes out, and what to expect on each.", ""]
        for place in sorted(todo, key=lambda q: (_place_order(q), q)):
            m = re.match(r"^page (\d+)$", place)
            for kind, strings in sorted(todo[place].items()):
                if kind == "flagged by the reviewer":
                    line = f"Flagged by the reviewer: {'; '.join(strings)}"
                else:
                    shown = ", ".join(f'"{x}"' for x in strings[:4])
                    more = f" and {len(strings) - 4} more" if len(strings) > 4 else ""
                    line = f"{len(strings)} {kind}: {shown}{more}"
                summary.append(f"  {place} — {line}")
                if m:
                    notes.setdefault(int(m.group(1)), []).append(line)
        if len(summary) == 5:
            summary = []
        return notes, summary

    def _report(self, res: pt.PatchResult, ver: pt.Verification, rows: list[dict],
                out_dwg: dict | None = None) -> str:
        """The report someone reads before sending the drawing on.

        It used to open with a column of counters -- entities patched, ASCII
        forms, line-work fingerprints -- which are my numbers, not theirs, and
        buried the one question they have under them. It now answers that
        question first, says which pages to look at and what to look for, and
        keeps the engineering at the bottom where it is still there when a
        fault needs chasing.
        """
        m = self.meta
        t = _r(self.dir / "translations.json")
        sheet = "page" if self.fmt == "pdf" else "sheet"
        pages = (m.get("stages", {}).get("inventory", {}) or {}).get("pages")
        todo = _to_check(rows, res.overflow, m.get("flags") or {})
        unapproved = [r for r in rows if not r["approved"]]
        links = (m.get("stages", {}).get("inventory", {}) or {}).get("links") or []

        if not ver.ok:
            verdict = ["**Do not send this on yet.** The check that the drawing itself was not altered",
                       "did not pass, which should never happen. Send this report to Allan.",
                       *[f"- {p}" for p in ver.problems]]
        elif not todo:
            verdict = [f"**Ready to send.** Every string was translated and written in, and the drawing",
                       "itself is untouched -- only the text differs from the original."]
        else:
            n = len(todo)
            verdict = [f"**Ready to send, with {n} {sheet}{'' if n == 1 else 's'} worth a glance first.**",
                       "",
                       "Nothing is missing: all the text is in the drawing. What is listed below either",
                       f"runs wider than the space it was given, or nobody approved it. Whoever takes this",
                       "on can fix any of it in DWG in a few seconds, once they know where to look."]

        out_dwg = out_dwg or {}
        if out_dwg.get("dwg_written") is False:
            verdict = verdict + [
                "",
                "**The DWG could not be written.** The translation itself is finished and the",
                "drawing is correct -- download the DXF and save it as DWG from AutoCAD. Send",
                "this report to Allan so the converter gets looked at.",
                f"- {out_dwg.get('dwg_error', 'no reason given')}"]

        lines = [
            f"# {m['name']}",
            "",
            f"{m['source']} to {m['target']}"
            + (f" · {pages} pages" if pages else "")
            + f" · {time.strftime('%d %B %Y')}",
            "",
            *verdict,
            "",
        ]

        if todo:
            lines += [f"## {sheet.capitalize()}s to look at", ""]
            for place in sorted(todo, key=lambda q: (_place_order(q), q)):
                for kind, strings in sorted(todo[place].items()):
                    if kind == "flagged by the reviewer":
                        lines.append(f"- **{place}** — flagged by the reviewer: {'; '.join(strings)}")
                        continue
                    shown = ", ".join(f'"{x}"' for x in strings[:4])
                    more = f" and {len(strings) - 4} more" if len(strings) > 4 else ""
                    lines.append(f"- **{place}** — {len(strings)} {kind}: {shown}{more}")
            lines.append("")

        if links:
            lines += ["## Files this drawing points at but does not contain", "",
                      "A picture or another drawing was placed into this one by reference. It is not",
                      "inside the file, so it is blank here and its file name may be drawn across the",
                      "sheet instead. That name is a path, not a label, and is left untranslated.",
                      "Ask the sender for these:", "",
                      *[f"- `{f}`" for f in links], ""]

        lines += [
            "## What was done", "",
            f"- {len(rows)} different strings translated, written into {res.patched} places in the file",
            f"- {sum(1 for r in rows if r['approved'])} approved"
            + (f", {len(unapproved)} left in the original language" if unapproved else ""),
            f"- {res.width_factors} made narrower so they would fit their space",
            *([f"- {res.added_lines} given an extra line below, where the cell was too narrow"] if res.added_lines else []),
            *([f"- {res.boxed} text boxes pulled in to the cell they sit in"] if res.boxed else []),
            *([f"- {res.widened_forms} full-width characters changed to ASCII so the Latin font could draw them"]
              if res.widened_forms else []),
            *([f"- Written back out as a DWG, at the {m.get('dwg_release', '')} release it arrived as"]
              if out_dwg.get("dwg_written") else []),
            f"- Geometry {'unchanged' if ver.ok else 'CHANGED -- see above'}: nothing was moved, resized or deleted",
            "",
            "## If something looks wrong", "",
            "Open the **Before** view at the same place and compare. Drawings often arrive with",
            "text already overrunning its own cells, and where the original did it the translation",
            "will too. If the original was clean and this is not, use **Report a problem**.",
            "",
            "## Technical detail", "",
            f"- Model {t.get('model')}, mode {t.get('mode')}",
            f"- Entities patched {res.patched}, narrowed {res.width_factors}, lines added {res.added_lines},"
            f" boxes pulled in {res.boxed}, ASCII forms {res.widened_forms}",
            f"- Still overflowing after narrowing: {len(res.overflow)}",
            *[f"  - {next((r['place'] for r in rows if r['id'] == i), '') or i}: "
              f"{next((r['display'][:70] for r in rows if r['id'] == i), '')!r}" for i in res.overflow],
            f"- Text styles changed for the target font: {len(res.style_changes)}",
            *[f"  - {x}" for x in res.style_changes],
            f"- Fonts named inside the text, re-pointed at a Japanese face: {res.inline_fonts}",
            f"- Callouts whose cached picture was dropped so the new text shows: {res.proxies_cleared}",
            f"- Verification: geometry unchanged {'yes' if ver.ok else 'NO'};"
            f" line-work {ver.entities_before} before, {ver.entities_after} after;"
            f" text {ver.text_before} before, {ver.text_after} after",
            *[f"  - Problem: {x}" for x in ver.problems],
            f"- Tokens: input {t.get('usage', {}).get('input', 0)},"
            f" cache reads {t.get('usage', {}).get('cache_read', 0)},"
            f" output {t.get('usage', {}).get('output', 0)}",
            "",
        ]
        return "\n".join(lines) + "\n"

    def run_all(self, mode: str = "claude", model: str | None = None, auto_approve: bool = True) -> dict:
        self.inventory(); self.prepare(); info = self.translate(mode, model)
        if auto_approve:
            self.approve_all_ok()
        return {"translate": info, "patch": self.patch()}
