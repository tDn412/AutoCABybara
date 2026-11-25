-- Sample resource of the starter. Forward only: never edit this file after it ran
-- on lab or prod; change the schema with a new numbered file.
CREATE TABLE IF NOT EXISTS notes (
    note_id    uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    title      text        NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    body       text        NOT NULL DEFAULT '' CHECK (char_length(body) <= 5000),
    created_by text        NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Keyset pagination: ORDER BY created_at DESC, note_id DESC.
CREATE INDEX IF NOT EXISTS notes_created_at_note_id_idx
    ON notes (created_at DESC, note_id DESC);
