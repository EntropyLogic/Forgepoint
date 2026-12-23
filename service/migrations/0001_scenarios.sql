-- Input files are stored once by content. The database checks the hash itself.
CREATE TABLE input_file (
    sha256  text PRIMARY KEY,
    content bytea NOT NULL,
    CHECK (sha256 = encode(sha256(content), 'hex'))
);

CREATE TABLE snapshot (
    id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{64}$')
);

CREATE TABLE snapshot_file (
    snapshot_id text NOT NULL REFERENCES snapshot (id),
    path        text NOT NULL,
    sha256      text NOT NULL REFERENCES input_file (sha256),
    PRIMARY KEY (snapshot_id, path)
);

CREATE TABLE scenario (
    id             uuid PRIMARY KEY,
    name           text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 80),
    created_at     timestamptz NOT NULL DEFAULT now(),
    engine_version text NOT NULL,
    snapshot_id    text NOT NULL REFERENCES snapshot (id),
    inputs         jsonb NOT NULL,
    result         jsonb NOT NULL,
    result_sha256  text NOT NULL CHECK (result_sha256 ~ '^[0-9a-f]{64}$')
);

CREATE INDEX scenario_newest ON scenario (created_at DESC, id);
