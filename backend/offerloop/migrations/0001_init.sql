-- 0001: Phase 1 tables.
-- Never edit a migration after it has run on real data. Add a new numbered file instead.
-- Dates are ISO 8601 text. JSON columns hold structured data that SQLite doesn't need to query.

-- Key/value settings (weekly goal, daily Claude limit, model, theme, ...).
CREATE TABLE settings (
    key         TEXT PRIMARY KEY,
    value_json  TEXT NOT NULL
);

-- Contact details, stored once. Single row (id is always 1).
CREATE TABLE contact (
    id        INTEGER PRIMARY KEY CHECK (id = 1),
    name      TEXT NOT NULL DEFAULT '',
    headline  TEXT NOT NULL DEFAULT '',
    email     TEXT NOT NULL DEFAULT '',
    phone     TEXT NOT NULL DEFAULT '',
    location  TEXT NOT NULL DEFAULT '',
    linkedin  TEXT NOT NULL DEFAULT '',
    github    TEXT NOT NULL DEFAULT '',
    portfolio TEXT NOT NULL DEFAULT ''
);

-- Master CV facts. Every save stores a full snapshot of all facts, so a
-- "CV version" is simply a row id here and old versions never change.
CREATE TABLE fact_versions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL,
    note          TEXT NOT NULL DEFAULT '',
    snapshot_json TEXT NOT NULL
);

-- Questions asked about things that might be missing from the facts.
-- Remembered so the same question is never asked twice.
CREATE TABLE fact_questions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    question_norm     TEXT NOT NULL UNIQUE,
    question          TEXT NOT NULL,
    answer            TEXT CHECK (answer IN ('yes', 'no')),
    created_fact_key  TEXT,
    asked_at          TEXT NOT NULL,
    answered_at       TEXT
);

CREATE TABLE jobs (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at         TEXT NOT NULL,
    raw_text           TEXT NOT NULL,          -- kept forever; adverts get taken down
    norm_hash          TEXT NOT NULL,          -- hash of normalised text, for duplicate checks
    company            TEXT,
    title              TEXT,
    location           TEXT,
    work_type          TEXT,
    salary             TEXT,
    date_posted        TEXT,
    date_posted_basis  TEXT,                   -- the phrase it came from, e.g. "3 days ago"
    closing_date       TEXT,
    contact_person     TEXT,
    source             TEXT,
    status             TEXT NOT NULL DEFAULT 'saved',
    applied_at         TEXT,
    follow_up_on       TEXT,
    user_edits_json    TEXT NOT NULL DEFAULT '{}'  -- fields the user changed by hand
);
CREATE INDEX jobs_norm_hash ON jobs (norm_hash);

CREATE TABLE analyses (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id           INTEGER NOT NULL REFERENCES jobs (id),
    cache_key        TEXT NOT NULL,
    prompt_version   TEXT NOT NULL,
    schema_version   TEXT NOT NULL,
    fact_version_id  INTEGER NOT NULL REFERENCES fact_versions (id),
    engine           TEXT NOT NULL,            -- claude_code | manual | demo
    model            TEXT,
    status           TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    reply_json       TEXT,
    raw_output       TEXT,                     -- kept on failure, to improve error detection
    error_kind       TEXT,
    error_text       TEXT,
    queued_at        TEXT NOT NULL,
    started_at       TEXT,
    finished_at      TEXT
);
CREATE INDEX analyses_job ON analyses (job_id);
CREATE INDEX analyses_cache_key ON analyses (cache_key);

CREATE TABLE scores (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id      INTEGER NOT NULL REFERENCES analyses (id),
    weights_version  TEXT NOT NULL,
    total            REAL NOT NULL,
    parts_json       TEXT NOT NULL,
    dealbreaker      INTEGER NOT NULL DEFAULT 0,
    verdict          TEXT NOT NULL,
    contact_chance   TEXT NOT NULL
);

CREATE TABLE tailored_cvs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id           INTEGER NOT NULL REFERENCES jobs (id),
    analysis_id      INTEGER NOT NULL REFERENCES analyses (id),
    fact_version_id  INTEGER NOT NULL REFERENCES fact_versions (id),
    lines_json       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

-- The exact CV sent for an application.
CREATE TABLE cv_snapshots (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id           INTEGER NOT NULL REFERENCES jobs (id),
    tailored_cv_id   INTEGER REFERENCES tailored_cvs (id),
    html             TEXT NOT NULL,
    pdf_path         TEXT,
    cut_items_json   TEXT NOT NULL DEFAULT '[]',
    created_at       TEXT NOT NULL
);

-- Every status change and user action. Stats, XP and timelines are built from this.
CREATE TABLE events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id     INTEGER REFERENCES jobs (id),
    type       TEXT NOT NULL,
    at         TEXT NOT NULL,
    data_json  TEXT NOT NULL DEFAULT '{}',
    undone_at  TEXT
);
CREATE INDEX events_job ON events (job_id);

-- One row per Claude call attempt, for the daily limit.
CREATE TABLE claude_calls (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    at           TEXT NOT NULL,
    local_date   TEXT NOT NULL,              -- YYYY-MM-DD in local time; the day resets at midnight
    analysis_id  INTEGER REFERENCES analyses (id),
    attempt      INTEGER NOT NULL DEFAULT 1,
    outcome      TEXT
);
CREATE INDEX claude_calls_date ON claude_calls (local_date);
