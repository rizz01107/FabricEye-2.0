import hashlib
import uuid

from database.db import transaction
from database.repositories.repos import InspectionRepository
from reports.pdf_generator import build_report


class ReportService:
    def __init__(self, conn, images, registry):
        self.c = conn
        self.images = images
        self.registry = registry

    def generate(self, inspection_id, user_id):
        repo = InspectionRepository(self.c)
        insp = repo.get(inspection_id)
        if not insp or insp["status"] != "completed":
            raise LookupError("inspection not found or not completed")
        rel = f"reports/{insp['inspection_code']}_{uuid.uuid4().hex[:8]}.pdf"
        path = build_report(insp, self.images.root, self.images.root / rel, self.registry.status())
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        with transaction(self.c):
            rid = repo.add_report(inspection_id, rel, sha, user_id)
        return rid, rel
