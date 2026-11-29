import json
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ai_builder.models import Project
from ai_builder.page_catalog import verify_built_pages


class Command(BaseCommand):
    help = "Attach a technically verified local run to an existing cinematic project."

    def add_arguments(self, parser):
        parser.add_argument("--project", required=True)
        parser.add_argument("--run", required=True)

    def handle(self, *args, **options):
        project = Project.objects.get(pk=options["project"])
        if project.engine != "cinematic":
            raise CommandError("Only cinematic projects can receive a verified run")
        run_name = options["run"].strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", run_name):
            raise CommandError("Invalid run directory")
        root = Path(settings.STUDIO_OUTPUT_ROOT).resolve()
        run = (root / run_name).resolve()
        try:
            run.relative_to(root)
        except ValueError:
            raise CommandError("Run escaped output root")
        report_path = run / "quality-report" / "quality-report.json"
        if not (run / "dist" / "index.html").is_file() or not report_path.is_file():
            raise CommandError("Run has no built preview or quality report")
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise CommandError("Invalid quality report")
        if report.get("passed") is not True or report.get("functionalPassed") is not True:
            raise CommandError("Only fully passed runs can be attached")
        if not verify_built_pages(run / "dist", project.pages):
            raise CommandError("Run does not contain all required project pages")
        project.generation_status = "complete"
        project.generation_stage = "verified"
        project.generation_error = ""
        project.run_directory = run_name
        project.save(update_fields=["generation_status", "generation_stage", "generation_error", "run_directory", "updated_at"])
        self.stdout.write(self.style.SUCCESS(f"Attached verified run {run_name} to {project.pk}"))
