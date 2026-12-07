"""Price an EZ CAM process plan with explicit shop rates.

EZ CAM decides how a part is made (``ezcam.process_plan.v1``); EZstimate turns
that method into cost. Rates and material cost always come from the caller.
CAM time that is unknown is an error unless a person supplies it, and time
components the CAM estimate excluded are listed so a quote never looks more
complete than its basis.
"""
import argparse
import hashlib
import json

from .route_estimate import estimate

SCHEMA = "ezstimate.cam_route_estimate.v1"
MILLING = ("face", "drill", "pocket", "profile", "chamfer", "other")
ROUTE = {**{p: ("machining", "minutes") for p in MILLING},
         "press_brake": ("brake", "bends"), "laser_cut": ("laser", "length_mm")}
METRIC = {"bends": "bends", "length_mm": "cut_length_mm"}


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _check_plan(plan):
    if not isinstance(plan, dict) or plan.get("schema") != "ezcam.process_plan.v1":
        raise ValueError("unrecognized CAM plan contract")
    body = {k: v for k, v in plan.items() if k not in ("content_sha256", "plan_id")}
    digest = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
    if plan.get("content_sha256") != digest or plan.get("plan_id") != f"ezcam-plan-{digest[:16]}":
        raise ValueError("CAM plan checksum does not match its content")
    if plan.get("status") != "review_required" or plan.get("production_release") is not False:
        raise ValueError("only review-required CAM plans may be priced as drafts")
    if not isinstance(plan.get("operations"), list) or not plan["operations"]:
        raise ValueError("CAM plan has no operations")


def route_spec_from_cam_plan(plan, *, quantity, material_each, rates, scrap_percent=0,
                             gross_margin_percent=0, overrides=None):
    """Build a route_estimate spec. ``rates`` maps route process -> {rate_per_unit, setup_cost?}."""
    _check_plan(plan)
    overrides = overrides or {}
    if not isinstance(rates, dict) or not isinstance(overrides, dict):
        raise ValueError("rates and overrides must be objects")
    operations, warnings = [], []
    for op in sorted(plan["operations"], key=lambda o: o["sequence"]):
        op_id = op["operation_id"]
        if op.get("process") not in ROUTE:
            raise ValueError(f"{op_id}: no costing route for process {op.get('process')}")
        process, unit = ROUTE[op["process"]]
        rate = rates.get(process)
        if not isinstance(rate, dict) or "rate_per_unit" not in rate:
            raise ValueError(f"{op_id}: explicit {process} rate_per_unit required")
        manual = overrides.get(op_id, {})
        time = op.get("time") or {}
        if unit == "minutes":
            known, setup = time.get("known_cycle_min"), time.get("setup_min")
            amount = manual.get("minutes", None if known is None else known - (setup or 0))
            source = "person override" if "minutes" in manual else f"EZ CAM {time.get('method')}"
        else:
            amount = manual.get(unit, (op.get("metrics") or {}).get(METRIC[unit]))
            source = "person override" if unit in manual else "EZ CAM metrics"
        if amount is None:
            raise ValueError(f"{op_id}: {unit} unknown in CAM plan; supply an override")
        if time.get("excluded") and "minutes" not in manual and unit == "minutes":
            warnings.append(f"{op_id}: CAM time excludes {', '.join(time['excluded'])}")
        operations.append({"process": process, unit: amount, "rate_per_unit": rate["rate_per_unit"],
                           "setup_cost": rate.get("setup_cost", 0), "cam_operation_id": op_id,
                           "basis": source})
    for note in plan.get("warnings") or []:
        warnings.append(f"CAM plan: {note}")
    spec = {"quantity": quantity, "material_each": material_each, "scrap_percent": scrap_percent,
            "gross_margin_percent": gross_margin_percent, "operations": operations}
    return spec, warnings


def estimate_cam_plan(plan, **kwargs):
    spec, warnings = route_spec_from_cam_plan(plan, **kwargs)
    priced = estimate({**spec, "operations": [{k: v for k, v in op.items() if k not in ("cam_operation_id", "basis")}
                                              for op in spec["operations"]]})
    for line, op in zip(priced["operations"], spec["operations"]):
        line["cam_operation_id"], line["basis"] = op["cam_operation_id"], op["basis"]
    return {"schema": SCHEMA, "cam_plan_id": plan["plan_id"], "cam_plan_content_sha256": plan["content_sha256"],
            "part": plan.get("part"), "estimate": priced, "warnings": warnings, "status": "draft_review"}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Price an EZ CAM process plan with explicit rates")
    parser.add_argument("plan", help="ezcam.process_plan.v1 JSON")
    parser.add_argument("pricing", help="JSON with quantity, material_each, rates and optional overrides")
    args = parser.parse_args(argv)
    with open(args.plan, encoding="utf-8") as f:
        plan = json.load(f)
    with open(args.pricing, encoding="utf-8") as f:
        pricing = json.load(f)
    print(json.dumps(estimate_cam_plan(plan, **pricing), indent=2))


if __name__ == "__main__":
    main()
