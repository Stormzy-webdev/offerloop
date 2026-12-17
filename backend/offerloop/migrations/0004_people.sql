-- People you contact about a job. Added by hand only: Offerloop never looks anyone up.
CREATE TABLE people (
    id          INTEGER PRIMARY KEY,
    job_id      INTEGER NOT NULL REFERENCES jobs (id),
    name        TEXT NOT NULL,
    role        TEXT NOT NULL DEFAULT '',
    link        TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE INDEX people_job ON people (job_id);