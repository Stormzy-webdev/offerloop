-- Answer bank: answers to questions that application forms keep asking.
-- Questions are seeded with EMPTY answers: Offerloop never invents your salary or reasons.
CREATE TABLE answers (
    id          INTEGER PRIMARY KEY,
    question    TEXT NOT NULL,
    answer      TEXT NOT NULL DEFAULT '',
    position    INTEGER NOT NULL,
    updated_at  TEXT
);

INSERT INTO answers (question, position) VALUES
    ('Notice period', 1),
    ('Salary expectation', 2),
    ('Location and transport', 3),
    ('Why this role?', 4),
    ('Why are you moving from 3D and VR into software?', 5),
    ('Your strongest project', 6);