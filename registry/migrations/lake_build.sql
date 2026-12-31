CREATE TRIGGER IF NOT EXISTS result_checks_build BEFORE INSERT ON results
BEGIN
  SELECT CASE WHEN NOT EXISTS(
    SELECT 1 FROM subjects s JOIN control c ON c.id=1 AND c.current_sha=s.baseline
      JOIN nonces n ON n.task=s.id AND n.used_by=s.run AND n.sealed_at IS NOT NULL
    WHERE s.id=NEW.task AND s.claim=NEW.claim AND s.semantic=NEW.semantic
      AND s.variant='NORMAL' AND s.state='PENDING' AND s.expires>unixepoch()
      AND s.job_state='ALL_GREEN' AND s.subject_hash IS NOT NULL AND s.report_hash IS NOT NULL
      AND json_extract(NEW.kernel,'$.mode')='lake-build'
      AND json_extract(NEW.kernel,'$.build')=0 AND json_type(NEW.kernel,'$.no_sorry')='true'
      AND NEW.reference=json_extract(NEW.kernel,'$.log')
  ) THEN RAISE(ABORT,'invalid promotion') END;
  SELECT CASE WHEN EXISTS(SELECT 1 FROM conflicts WHERE active=1 AND semantic=NEW.semantic)
    THEN RAISE(ABORT,'unresolved conflict') END;
END;
DROP TRIGGER IF EXISTS result_checks;

CREATE TRIGGER IF NOT EXISTS evidence_archives_binding_v3 BEFORE INSERT ON evidence_archives
BEGIN
  SELECT CASE WHEN length(NEW.run) NOT BETWEEN 1 AND 20 OR substr(NEW.run,1,1)='0'
    OR NEW.run GLOB '*[^0-9]*' OR NEW.acknowledged<=0 OR NEW.candidate=NEW.commit_sha
    OR NEW.candidate GLOB '*[^a-f0-9]*' OR NEW.commit_sha GLOB '*[^a-f0-9]*'
    OR NEW.tree_oid GLOB '*[^a-f0-9]*' OR NEW.manifest_sha256 GLOB '*[^a-f0-9]*'
    OR NEW.files_sha256 GLOB '*[^a-f0-9]*'
    THEN RAISE(ABORT,'archive invalid identity') END;
  SELECT CASE WHEN NOT EXISTS(
    SELECT 1 FROM subjects s JOIN results r ON r.task=s.id AND r.claim=s.claim AND r.semantic=s.semantic
    WHERE s.id=NEW.task AND r.id=NEW.result AND s.run=NEW.run AND s.head=NEW.candidate
      AND NEW.commit_sha<>s.baseline AND r.active=1 AND s.finished>0 AND s.state='CERTIFIED'
      AND s.variant='NORMAL' AND s.job_state='ALL_GREEN' AND s.code=r.polarity
  ) THEN RAISE(ABORT,'archive result changed') END;
END;
DROP TRIGGER IF EXISTS evidence_archives_once;
DROP TRIGGER IF EXISTS evidence_archives_binding_v2;
