"""SQLite schema with versioned migrations."""

MIGRATIONS = [
    # v1: initial schema
    """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL DEFAULT '',
        role TEXT NOT NULL DEFAULT 'inspector' CHECK (role IN ('admin','inspector')),
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        last_login_at TEXT
    );
    CREATE TABLE lots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lot_number TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE rolls (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lot_id INTEGER NOT NULL REFERENCES lots(id) ON DELETE RESTRICT,
        roll_number TEXT NOT NULL,
        fabric_type TEXT NOT NULL,
        fabric_composition TEXT,
        fabric_color TEXT,
        production_batch TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (lot_id, roll_number)
    );
    CREATE TABLE model_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source TEXT NOT NULL CHECK (source IN ('roboflow','yolo','fusion')),
        version TEXT NOT NULL,
        details_json TEXT,
        weights_sha256 TEXT,
        registered_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (source, version)
    );
    CREATE TABLE dataset_metadata (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        dataset_version TEXT NOT NULL UNIQUE,
        summary_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE inspections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        inspection_code TEXT NOT NULL UNIQUE,
        roll_id INTEGER NOT NULL REFERENCES rolls(id) ON DELETE RESTRICT,
        user_id INTEGER NOT NULL REFERENCES users(id),
        inspector_name TEXT NOT NULL,
        inspection_date TEXT NOT NULL,
        notes TEXT,
        image_sha256 TEXT NOT NULL,
        original_path TEXT NOT NULL,
        annotated_path TEXT,
        heatmap_path TEXT,
        image_width INTEGER NOT NULL,
        image_height INTEGER NOT NULL,
        px_per_mm REAL,
        status TEXT NOT NULL DEFAULT 'processing' CHECK (status IN ('processing','completed','failed')),
        decision TEXT CHECK (decision IN ('PASS','REJECT','REVIEW')),
        review_resolved INTEGER NOT NULL DEFAULT 0,
        roboflow_status TEXT,
        yolo_status TEXT,
        error TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (roll_id, image_sha256)
    );
    CREATE INDEX idx_inspections_created ON inspections(created_at);
    CREATE INDEX idx_inspections_decision ON inspections(decision);
    CREATE TABLE model_predictions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        inspection_id INTEGER NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
        model_version_id INTEGER REFERENCES model_versions(id),
        model_source TEXT NOT NULL CHECK (model_source IN ('roboflow','yolo')),
        status TEXT NOT NULL,
        error TEXT,
        latency_ms REAL,
        raw_response_json TEXT,
        UNIQUE (inspection_id, model_source)
    );
    CREATE TABLE detection_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        inspection_id INTEGER NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK (kind IN ('raw','fused')),
        model_source TEXT NOT NULL,
        class_id INTEGER,
        class_name TEXT NOT NULL,
        original_class TEXT,
        confidence REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
        x1 REAL NOT NULL, y1 REAL NOT NULL, x2 REAL NOT NULL, y2 REAL NOT NULL,
        match_status TEXT,
        sources TEXT,
        severity TEXT,
        severity_score REAL,
        CHECK (x2 >= x1 AND y2 >= y1)
    );
    CREATE INDEX idx_det_insp ON detection_results(inspection_id, kind);
    CREATE TABLE defect_measurements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        detection_id INTEGER NOT NULL UNIQUE REFERENCES detection_results(id) ON DELETE CASCADE,
        width_px REAL, height_px REAL, bbox_area_px REAL, bbox_area_fraction REAL,
        aspect_ratio REAL, region TEXT, nearest_defect_px REAL,
        width_mm REAL, height_mm REAL, details_json TEXT
    );
    CREATE TABLE quality_assessments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        inspection_id INTEGER NOT NULL UNIQUE REFERENCES inspections(id) ON DELETE CASCADE,
        decision TEXT NOT NULL CHECK (decision IN ('PASS','REJECT','REVIEW')),
        quality_index REAL NOT NULL,
        defect_density_score REAL,
        model_agreement_score REAL,
        inspection_confidence REAL,
        severity_distribution_json TEXT,
        explanation_json TEXT,
        recommendations_json TEXT,
        analysis_json TEXT
    );
    CREATE TABLE reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        inspection_id INTEGER NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
        path TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        generated_by INTEGER REFERENCES users(id),
        generated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE app_settings (
        key TEXT PRIMARY KEY,
        value_json TEXT NOT NULL,
        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    """,
    # v2: background inspection jobs with real stage progress
    """
    CREATE TABLE inspection_jobs (
        id TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id),
        status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed')),
        stages_json TEXT NOT NULL,
        inspection_id INTEGER REFERENCES inspections(id) ON DELETE SET NULL,
        duplicate INTEGER NOT NULL DEFAULT 0,
        error TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX idx_jobs_user ON inspection_jobs(user_id, created_at);
    """,
]
