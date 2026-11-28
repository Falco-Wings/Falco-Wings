"""Sentinel-1 radar path, run by Step Functions (the real openEO job outlasts Lambda's 15 min).
Demo mode: the scenario's openEO results (real CDSE run) are precomputed in S3; the job
submission and polling steps are replayed with short waits so the asynchronous arrival is visible."""
import uuid
from common import put_state, log, s3_json, scenario


def submit_handler(event, context):
    sc = scenario()
    p = event.get("pass") or sc["default_pass"]
    if p not in sc["passes"]:
        p = sc["default_pass"]
    sat, t = sc["passes"][p]["platform"], sc["passes"][p]["time"]
    job = "j-" + uuid.uuid4().hex[:24]
    log("sentinel", f"CDSE catalogue: {sat} IW GRD VV+VH over watch area at {t}. Submitting openEO job {job}")
    put_state("S1", "processing", {"pass": p, "platform": sat, "time": t, "job_id": job}, stage="openEO job queued on CDSE")
    return {**event, "pass": p, "job_id": job, "platform": sat, "time": t, "file": sc["passes"][p]["file"]}


def poll_handler(event, context):
    put_state("S1", "processing", {"pass": event["pass"], "platform": event["platform"], "time": event["time"],
                                   "job_id": event["job_id"]}, stage="sigma0 + land mask + threshold running")
    log("sentinel", f"openEO job {event['job_id']} running: sar_backscatter sigma0, WorldCover mask, VV/VH > 0.3")
    return event


def vectorise_handler(event, context):
    p = event["pass"]
    d = s3_json(event.get("file") or f"data/s1_{p}.json")
    dets = d["detections"]
    by = {}
    for x in dets:
        by[x["status"]] = by.get(x["status"], 0) + 1
    body = {**{k: d[k] for k in ("pass", "time", "platform", "backdrop", "source")}, "filtered": d.get("filtered"), "job_id": event["job_id"],
            "counts": by, "n": len(dets), "detections": dets}
    put_state("S1", "arrived", body)
    log("sentinel", f"{d['platform']} {d['time']}: {len(dets)} radar objects "
                    f"({by.get('dark_candidate', 0)} dark candidates, {by.get('ais_present', 0)} with AIS, "
                    f"{by.get('static_object', 0)} static, {by.get('in_port', 0)} in port)", level="alert")
    return {"ok": True, "n": len(dets)}
