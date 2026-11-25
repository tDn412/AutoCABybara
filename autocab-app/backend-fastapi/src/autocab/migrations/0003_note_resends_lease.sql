-- Lease on note-resend claims (forward only, 0002 stays as it ran).
-- claimed_at (from 0002) is now the time of the LAST claim: a claim older than the lease
-- of the task (CLAIM_LEASE in modules/notes/task.py) can be taken over by a retry, which
-- sets claimed_at = now() again.
-- claims counts how many attempts took the key. A 'sent' row with claims > 1 means a
-- lease ran out once: that note may have been posted more than once (at-least-once).
ALTER TABLE note_resends
    ADD COLUMN IF NOT EXISTS claims integer NOT NULL DEFAULT 1 CHECK (claims >= 1);
