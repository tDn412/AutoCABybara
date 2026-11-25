-- Idempotency of the note-resend task: one row per resend_key.
-- 'claimed' = a run took the key (send not confirmed yet, a retry sends again);
-- 'sent' = posted to Netchat, a later run with the same key does nothing.
-- No foreign key to notes: deleting a note keeps the history of what was sent.
CREATE TABLE IF NOT EXISTS note_resends (
    resend_key text        PRIMARY KEY CHECK (char_length(resend_key) BETWEEN 1 AND 200),
    note_id    uuid        NOT NULL,
    status     text        NOT NULL CHECK (status IN ('claimed', 'sent')),
    claimed_at timestamptz NOT NULL DEFAULT now(),
    sent_at    timestamptz,
    CHECK ((status = 'sent') = (sent_at IS NOT NULL))
);
