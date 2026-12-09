"""Create a demonstration project for an existing user.

    python -m apps.api.seed --email you@example.org [--with-pilot]

Adds the public-domain GAD-7, runs the offline adaptation agents on every item and (optionally) a clearly
labelled SYNTHETIC pilot dataset. Intended for demos and onboarding only.
"""
import argparse
import sys

from sqlalchemy import select

from apps.api import models
from apps.api.config import get_settings
from apps.api.database import Base, SessionLocal, engine
from apps.api.services import AIServices, audit, build_request, persist_result
from packages.ingestion.extractor import DEFAULT_RESPONSE_OPTIONS, GAD7, sample_gad7
from packages.psychometrics.engine import prepare_responses, synthetic_pilot


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email", required=True, help="Owner of the demo project (must already be registered)")
    ap.add_argument("--with-pilot", action="store_true", help="Also add a SYNTHETIC pilot dataset")
    args = ap.parse_args()

    settings = get_settings()
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    ai = AIServices(settings)
    with SessionLocal() as db:
        user = db.scalar(select(models.User).where(models.User.email == args.email.lower()))
        if not user:
            print(f"No user with email {args.email}; register first.", file=sys.stderr)
            return 1
        project = models.Project(name="Demo: Hindi adaptation of GAD-7", owner_id=user.id, status="REVIEWING",
                                 description="Demonstration project created by the seed script.",
                                 construct="Generalized Anxiety")
        db.add(project)
        db.flush()
        ext = sample_gad7()
        inst = models.Instrument(project_id=project.id, name=ext.name, construct=ext.construct,
                                 source="Spitzer et al. (2006)", license=GAD7["license"],
                                 response_options=list(DEFAULT_RESPONSE_OPTIONS))
        db.add(inst)
        db.flush()
        inst.translated_response_options = ai.translate_options(inst.response_options, "Hindi")
        for it in ext.items:
            item = models.Item(instrument_id=inst.id, item_number=it.item_number, original_text=it.original_text,
                               construct=it.construct, response_options=it.response_options)
            db.add(item)
            db.flush()
            db.refresh(item)
            result = ai.orchestrator.run(build_request(item, project, num_candidates=settings.num_candidates))
            persist_result(db, item, result, user, ai.weights.as_dict())
        if args.with_pilot:
            clean, dropped = prepare_responses(synthetic_pilot(150, len(ext.items), prefix="GAD"))
            db.add(models.PilotDataset(project_id=project.id, name="SYNTHETIC demo data (not real participants)",
                                       columns=list(clean.columns), data=clean.values.tolist(),
                                       dropped_columns=dropped, uploaded_by=user.id))
        audit(db, user, "seed_demo", "project", project.id, project.id)
        db.commit()
        print(f"Created demo project #{project.id} for {user.email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
