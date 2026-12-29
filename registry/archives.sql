-- Add after the existing registry schema. No edits to certified records.
CREATE TABLE IF NOT EXISTS evidence_archives(
  run TEXT PRIMARY KEY NOT NULL REFERENCES subjects(run),
  task TEXT NOT NULL UNIQUE REFERENCES subjects(id),
  result TEXT NOT NULL UNIQUE REFERENCES results(id),
  candidate TEXT NOT NULL CHECK(length(candidate)=40),
  commit_sha TEXT NOT NULL UNIQUE CHECK(length(commit_sha)=40),
  tree_oid TEXT NOT NULL CHECK(length(tree_oid)=40),
  manifest_sha256 TEXT NOT NULL CHECK(length(manifest_sha256)=64),
  files_sha256 TEXT NOT NULL CHECK(length(files_sha256)=64),
  acknowledged INTEGER NOT NULL DEFAULT(unixepoch())
);

CREATE TRIGGER IF NOT EXISTS evidence_archives_once BEFORE INSERT ON evidence_archives
BEGIN
  SELECT CASE WHEN EXISTS(
    SELECT 1 FROM evidence_archives WHERE run=NEW.run OR task=NEW.task
       OR result=NEW.result OR commit_sha=NEW.commit_sha
  ) THEN RAISE(ABORT,'archive already pinned') END;
  SELECT CASE WHEN NOT EXISTS(
    SELECT 1 FROM subjects s JOIN results r ON r.task=s.id
      JOIN manifests m ON m.task=s.id
    WHERE s.id=NEW.task AND s.run=NEW.run AND s.head=NEW.candidate
      AND r.id=NEW.result AND r.active=1 AND r.claim=s.claim
      AND s.finished IS NOT NULL AND s.state='CERTIFIED' AND s.job_state='ALL_GREEN'
      AND s.variant='NORMAL' AND s.code=r.polarity AND m.mismatch=0
      AND m.run_hash=r.reference AND s.subject_hash IS NOT NULL
      AND (SELECT count(*) FROM receipts WHERE task=s.id AND verified=1
           AND subject_hash=s.subject_hash AND consumed IS NOT NULL)=7
  ) THEN RAISE(ABORT,'archive result changed') END;
END;
CREATE TRIGGER IF NOT EXISTS evidence_archives_immutable BEFORE UPDATE ON evidence_archives
BEGIN SELECT RAISE(ABORT,'archive immutable'); END;
CREATE TRIGGER IF NOT EXISTS evidence_archives_keep BEFORE DELETE ON evidence_archives
BEGIN SELECT RAISE(ABORT,'archive immutable'); END;

-- Also install the stricter checks on databases that already have the first trigger.
CREATE TRIGGER IF NOT EXISTS evidence_archives_binding_v2 BEFORE INSERT ON evidence_archives
BEGIN
  SELECT CASE WHEN length(NEW.run) NOT BETWEEN 1 AND 20 OR substr(NEW.run,1,1)='0'
    OR NEW.run GLOB '*[^0-9]*' OR NEW.acknowledged<=0
    OR NEW.candidate=NEW.commit_sha
    OR NEW.candidate GLOB '*[^a-f0-9]*' OR NEW.commit_sha GLOB '*[^a-f0-9]*'
    OR NEW.tree_oid GLOB '*[^a-f0-9]*' OR NEW.manifest_sha256 GLOB '*[^a-f0-9]*'
    OR NEW.files_sha256 GLOB '*[^a-f0-9]*'
    THEN RAISE(ABORT,'archive invalid identity') END;
  SELECT CASE WHEN NOT EXISTS(
    SELECT 1 FROM subjects s JOIN results r ON r.task=s.id AND r.semantic=s.semantic
    WHERE s.id=NEW.task AND r.id=NEW.result AND s.run=NEW.run
      AND s.finished>0 AND s.pre_hash IS NOT NULL AND NEW.commit_sha<>s.baseline
      AND r.polarity=CASE s.phase WHEN 'ADMIT' THEN 'ADMITTED' WHEN 'REFUTE' THEN 'REFUTED'
          WHEN 'PROVE' THEN 'PROVED' WHEN 'REPLAY' THEN 'REPLAYED' END
      AND (SELECT count(*) FROM receipts WHERE task=s.id)=7
      AND (SELECT count(DISTINCT role) FROM receipts WHERE task=s.id AND consumed>0
           AND role IN ('R_MAP','R_TRACE','R_LOGIC','D_CLOSE','D_GAIN','VALUE','JUDGE'))=7
      AND (SELECT count(*) FROM events WHERE task=s.id)=4
      AND (SELECT count(DISTINCT kind) FROM events WHERE task=s.id
           AND kind IN ('RESERVE','BOUND','PENDING','FINAL'))=4
  ) THEN RAISE(ABORT,'archive result changed') END;
END;

CREATE TABLE IF NOT EXISTS direction_waves(
  task TEXT PRIMARY KEY NOT NULL REFERENCES subjects(id),
  kind TEXT NOT NULL CHECK(kind='DIRECTION_WAVE'),
  detail TEXT NOT NULL CHECK(json_valid(detail)),
  opened INTEGER NOT NULL DEFAULT(unixepoch())
);
