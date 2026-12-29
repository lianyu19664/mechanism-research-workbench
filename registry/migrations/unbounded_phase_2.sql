-- Install the guard before retiring its predecessor. All ledger checks remain active.
CREATE TRIGGER IF NOT EXISTS reserve_before_v2 BEFORE INSERT ON subjects
 BEGIN
 SELECT CASE WHEN NEW.baseline!=(SELECT current_sha FROM control WHERE id=1) OR NEW.expires<=unixepoch() THEN RAISE(ABORT,'stale dispatch') END;
 SELECT CASE WHEN (SELECT phase FROM control WHERE id=1)=1 AND EXISTS (SELECT 1 FROM subjects WHERE state IN ('QUEUED','RUNNING','PENDING')) THEN RAISE(ABORT,'wave limit') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM conflicts WHERE active=1 AND semantic=NEW.semantic) THEN RAISE(ABORT,'semantic locked') END;
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM budgets WHERE root=NEW.root AND blocked=0 AND no_gain<2 AND
  (hard_end IS NULL OR hard_end>=NEW.expires+CASE WHEN NEW.phase='ADMIT' THEN 4800 ELSE 0 END)
  AND token_limit>=tokens_spent+token_hold+NEW.charge+CASE WHEN NEW.phase='ADMIT' THEN 4000 ELSE 0 END
  AND cpu_limit>=cpu_spent+cpu_hold+NEW.cap+CASE WHEN NEW.phase='ADMIT' THEN 3600 ELSE 0 END) THEN RAISE(ABORT,'budget') END;
 END;
DROP TRIGGER IF EXISTS reserve_before;
