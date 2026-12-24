CREATE TABLE phrases (
    id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    text TEXT NOT NULL,
    variants TEXT NOT NULL,
    standard_form TEXT NOT NULL,
    meaning TEXT NOT NULL,
    language TEXT NOT NULL,
    status TEXT NOT NULL,
    confirmed_by TEXT NOT NULL,
    last_matched TEXT NOT NULL DEFAULT ''
);

CREATE TABLE lookups (
    id TEXT PRIMARY KEY,
    person TEXT NOT NULL,
    mode TEXT NOT NULL,
    input TEXT NOT NULL,
    result TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    failure TEXT NOT NULL DEFAULT '',
    trace_id TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '',
    prompt_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    seconds REAL NOT NULL DEFAULT 0
);
CREATE INDEX lookups_created_at ON lookups (created_at);

CREATE TABLE feedback (
    lookup_id TEXT NOT NULL REFERENCES lookups (id),
    person TEXT NOT NULL,
    verdict TEXT NOT NULL,
    correction TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (lookup_id, person)
);

CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    trace_id TEXT NOT NULL,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    seconds REAL NOT NULL,
    model TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    result TEXT NOT NULL,
    thinking_tokens INTEGER NOT NULL,
    answer_tokens INTEGER NOT NULL
);
CREATE INDEX events_trace_id ON events (trace_id);
