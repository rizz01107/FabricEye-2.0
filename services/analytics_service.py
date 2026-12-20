from database.repositories.repos import AnalyticsRepository


class AnalyticsService:
    def __init__(self, conn):
        self.r = AnalyticsRepository(conn)

    def dashboard(self):
        return {"summary": self.r.summary(), "defects": self.r.defect_distribution(),
                "severity": self.r.severity_distribution(), "trends": self.r.trends(30),
                "recent": self.r.recent(6), "models": self.r.model_runtime(), "agreement": self.r.agreement(),
                "density": self.r.density()}

    def full(self, days=90):
        return {**self.dashboard(), "trends": self.r.trends(days), "by_fabric": self.r.by_fabric(),
                "model_classes": self.r.model_classes(), "recent": self.r.recent(10)}
