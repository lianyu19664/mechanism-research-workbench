PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS baselines(
 sha TEXT PRIMARY KEY CHECK(length(sha)=40), tree_oid TEXT NOT NULL, manifest TEXT NOT NULL, policy TEXT NOT NULL,
 installed INTEGER NOT NULL DEFAULT(unixepoch()), predecessor TEXT REFERENCES baselines(sha));
CREATE TABLE IF NOT EXISTS control(id INTEGER PRIMARY KEY CHECK(id=1), current_sha TEXT NOT NULL REFERENCES baselines(sha), phase INTEGER NOT NULL DEFAULT 1 CHECK(phase IN(1,2)), wave INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS pinned_paths(sha TEXT NOT NULL REFERENCES baselines(sha), path TEXT NOT NULL, oid TEXT NOT NULL, digest TEXT NOT NULL CHECK(length(digest)=64), mode TEXT NOT NULL, PRIMARY KEY(sha,path));
CREATE TABLE IF NOT EXISTS budgets(
 root TEXT PRIMARY KEY, token_limit INTEGER NOT NULL CHECK(token_limit>0), cpu_limit INTEGER NOT NULL CHECK(cpu_limit>0),
 tokens_spent INTEGER NOT NULL DEFAULT 0, cpu_spent INTEGER NOT NULL DEFAULT 0,
 token_hold INTEGER NOT NULL DEFAULT 0, cpu_hold INTEGER NOT NULL DEFAULT 0,
 hard_end INTEGER, no_gain INTEGER NOT NULL DEFAULT 0, blocked INTEGER NOT NULL DEFAULT 0,
 CHECK(tokens_spent>=0 AND cpu_spent>=0 AND token_hold>=0 AND cpu_hold>=0),
 CHECK(tokens_spent+token_hold<=token_limit AND cpu_spent+cpu_hold<=cpu_limit));
CREATE TABLE IF NOT EXISTS claims(
 id TEXT PRIMARY KEY, root TEXT NOT NULL REFERENCES budgets(root), baseline TEXT NOT NULL REFERENCES baselines(sha),
 title TEXT NOT NULL, question TEXT NOT NULL, anchor TEXT NOT NULL, scope TEXT NOT NULL, spec_digest TEXT NOT NULL, semantic TEXT NOT NULL,
 priority INTEGER NOT NULL, stage TEXT NOT NULL DEFAULT 'READY', version INTEGER NOT NULL DEFAULT 1,
 origin_task TEXT, admitted TEXT, result_id TEXT, reason TEXT, updated INTEGER NOT NULL DEFAULT(unixepoch()));
CREATE TABLE IF NOT EXISTS routes(
 parent TEXT NOT NULL REFERENCES claims(id), child TEXT NOT NULL REFERENCES claims(id), relation TEXT NOT NULL,
 back TEXT NOT NULL CHECK(back IN('NECESSARY','LIFT','ROUTE_ONLY')), certificate TEXT NOT NULL, PRIMARY KEY(parent,child),CHECK(child<>parent));
CREATE TABLE IF NOT EXISTS work_queue(
 claim TEXT PRIMARY KEY REFERENCES claims(id), state TEXT NOT NULL, rank INTEGER NOT NULL, phase TEXT NOT NULL,
 lease TEXT, opened INTEGER NOT NULL DEFAULT(unixepoch()), closed INTEGER);
CREATE TABLE IF NOT EXISTS subjects(
 id TEXT PRIMARY KEY, claim TEXT NOT NULL REFERENCES claims(id), root TEXT NOT NULL REFERENCES budgets(root), semantic TEXT NOT NULL,
 phase TEXT NOT NULL CHECK(phase IN ('ADMIT','REFUTE','PROVE','REPLAY','DISCOVER')),
 variant TEXT NOT NULL CHECK(variant IN('NORMAL','SORRY','TAMPER','STALE','DIFF')),
 branch TEXT NOT NULL CHECK(substr(branch,1,7)='submit/'), head TEXT NOT NULL, baseline TEXT NOT NULL REFERENCES baselines(sha),
 prior TEXT, parent_result TEXT, run TEXT UNIQUE, attempt INTEGER NOT NULL, lineage TEXT NOT NULL, budget_id TEXT NOT NULL UNIQUE,
 subject_hash TEXT, seed_commit TEXT NOT NULL, seed TEXT NOT NULL, charge INTEGER NOT NULL, cap INTEGER NOT NULL,
 state TEXT NOT NULL, job_state TEXT, code TEXT, summary TEXT, report_hash TEXT, reports TEXT, pre_hash TEXT, 
 created INTEGER NOT NULL DEFAULT(unixepoch()), expires INTEGER NOT NULL, finished INTEGER,
 CHECK(attempt BETWEEN 1 AND 2), CHECK(charge>0 AND cap>0), UNIQUE(lineage,attempt));
CREATE INDEX IF NOT EXISTS subject_claim ON subjects(claim,phase,variant);
CREATE INDEX IF NOT EXISTS active_job ON subjects(state,expires);
CREATE UNIQUE INDEX IF NOT EXISTS single_lease ON subjects(claim) WHERE state IN('QUEUED','RUNNING','PENDING') AND variant='NORMAL';
CREATE TABLE IF NOT EXISTS nonces(nonce_hash TEXT PRIMARY KEY,task TEXT NOT NULL UNIQUE REFERENCES subjects(id), expires INTEGER NOT NULL, used_by TEXT UNIQUE, used_at INTEGER, sealed_at INTEGER);
CREATE TABLE IF NOT EXISTS oidc_uses(jti TEXT PRIMARY KEY,subject TEXT NOT NULL, purpose TEXT NOT NULL,ts INTEGER NOT NULL DEFAULT(unixepoch()));
CREATE TABLE IF NOT EXISTS holds(id TEXT PRIMARY KEY, root TEXT NOT NULL REFERENCES budgets(root),task TEXT NOT NULL UNIQUE REFERENCES subjects(id),token INTEGER NOT NULL,cpu INTEGER NOT NULL,charged_cpu INTEGER,closed INTEGER);
CREATE TABLE IF NOT EXISTS receipts(
 id TEXT PRIMARY KEY, task TEXT NOT NULL REFERENCES subjects(id), role TEXT NOT NULL, gate TEXT NOT NULL,
 reviewer TEXT NOT NULL,subject_hash TEXT NOT NULL,scope TEXT NOT NULL, evidence TEXT NOT NULL,
 payload TEXT NOT NULL, signature TEXT NOT NULL, verified INTEGER NOT NULL CHECK(verified IN(0,1)), expires INTEGER NOT NULL,consumed INTEGER,
 UNIQUE(task,role));
CREATE TABLE IF NOT EXISTS manifests(
 task TEXT PRIMARY KEY REFERENCES subjects(id),core_hash TEXT NOT NULL,run_hash TEXT NOT NULL,coverage TEXT NOT NULL, mutants INTEGER NOT NULL,
 cases INTEGER NOT NULL,mismatch INTEGER NOT NULL, reference TEXT NOT NULL,witness TEXT NOT NULL,source TEXT NOT NULL,inputs TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS results(
 id TEXT PRIMARY KEY, task TEXT UNIQUE NOT NULL REFERENCES subjects(id), claim TEXT NOT NULL REFERENCES claims(id),
 polarity TEXT NOT NULL, scope TEXT NOT NULL, semantic TEXT NOT NULL, verified_at INTEGER NOT NULL DEFAULT(unixepoch()),
 active INTEGER NOT NULL DEFAULT 1, kernel TEXT NOT NULL, reference TEXT NOT NULL, runner_sec INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS conflicts(semantic TEXT PRIMARY KEY,old_id TEXT NOT NULL,new_id TEXT NOT NULL,ts INTEGER NOT NULL DEFAULT(unixepoch()),active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS regressions(
 id TEXT PRIMARY KEY, claim TEXT NOT NULL REFERENCES claims(id), origin TEXT NOT NULL REFERENCES results(id),
 trace_hash TEXT NOT NULL, expected TEXT NOT NULL, github_blob TEXT NOT NULL,summary TEXT NOT NULL,created INTEGER NOT NULL DEFAULT(unixepoch()));
CREATE TABLE IF NOT EXISTS replays(task TEXT NOT NULL REFERENCES subjects(id), regression TEXT NOT NULL REFERENCES regressions(id), disposition TEXT NOT NULL, evidence TEXT NOT NULL, PRIMARY KEY(task,regression));
CREATE TABLE IF NOT EXISTS digests(
 id TEXT PRIMARY KEY, result TEXT NOT NULL REFERENCES results(id), kind TEXT NOT NULL, name TEXT NOT NULL, body TEXT NOT NULL, next_move TEXT NOT NULL, live INTEGER NOT NULL DEFAULT 1, created INTEGER NOT NULL DEFAULT(unixepoch()));
CREATE TABLE IF NOT EXISTS directives(id TEXT PRIMARY KEY, body TEXT NOT NULL,weight TEXT NOT NULL,created INTEGER NOT NULL DEFAULT(unixepoch()),until_wave INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'RECORDED');
CREATE TABLE IF NOT EXISTS disputes(id TEXT PRIMARY KEY,claim TEXT NOT NULL,task TEXT NOT NULL,obligation TEXT NOT NULL,challenge TEXT NOT NULL,round INTEGER NOT NULL CHECK(round IN(1,2)),resolution TEXT,UNIQUE(claim,obligation,round));
CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY,code TEXT UNIQUE,approved INTEGER, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT,kind TEXT NOT NULL,detail TEXT NOT NULL,ts INTEGER NOT NULL DEFAULT(unixepoch()));
CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY, kind TEXT NOT NULL, task TEXT NOT NULL, result TEXT NOT NULL, proof TEXT NOT NULL, created INTEGER NOT NULL DEFAULT(unixepoch()));
CREATE TABLE IF NOT EXISTS guards(id TEXT PRIMARY KEY, ok INTEGER NOT NULL CHECK(ok=1));
CREATE TRIGGER IF NOT EXISTS no_cycles BEFORE INSERT ON routes
 BEGIN
 SELECT CASE WHEN EXISTS (WITH RECURSIVE d(id) AS (VALUES(NEW.child) UNION SELECT r.child FROM routes r JOIN d ON r.parent=d.id) SELECT 1 FROM d WHERE id=NEW.parent) THEN RAISE(ABORT,'cycle') END;
 END;
CREATE TRIGGER IF NOT EXISTS baseline_locked BEFORE UPDATE ON baselines BEGIN SELECT RAISE(ABORT,'baseline immutable'); END;
CREATE TRIGGER IF NOT EXISTS baseline_keep BEFORE DELETE ON baselines BEGIN SELECT RAISE(ABORT,'baseline immutable'); END;
CREATE TRIGGER IF NOT EXISTS pinned_locked BEFORE UPDATE ON pinned_paths BEGIN SELECT RAISE(ABORT,'file immutable'); END;
CREATE TRIGGER IF NOT EXISTS pinned_keep BEFORE DELETE ON pinned_paths BEGIN SELECT RAISE(ABORT,'file immutable'); END;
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
CREATE TRIGGER IF NOT EXISTS reserve_after AFTER INSERT ON subjects
 BEGIN
 UPDATE budgets SET hard_end=coalesce(hard_end,unixepoch()+32400), token_hold=token_hold+NEW.charge, cpu_hold=cpu_hold+NEW.cap WHERE root=NEW.root;
 INSERT INTO holds(id,root,task,token,cpu) VALUES(NEW.budget_id,NEW.root,NEW.id,NEW.charge,NEW.cap);
 END;
CREATE TRIGGER IF NOT EXISTS settle_after AFTER UPDATE OF closed ON holds WHEN OLD.closed IS NULL AND NEW.closed IS NOT NULL
 BEGIN
 UPDATE budgets SET tokens_spent=tokens_spent+NEW.token, cpu_spent=cpu_spent+NEW.charged_cpu,
 token_hold=token_hold-NEW.token, cpu_hold=cpu_hold-NEW.cpu WHERE root=NEW.root;
 END;
CREATE TRIGGER IF NOT EXISTS forbid_reopen BEFORE UPDATE ON holds WHEN OLD.closed IS NOT NULL BEGIN SELECT RAISE(ABORT,'spent lease'); END;
CREATE TRIGGER IF NOT EXISTS reject_terminal BEFORE UPDATE ON subjects WHEN OLD.finished IS NOT NULL BEGIN SELECT RAISE(ABORT,'spent subject'); END;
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
CREATE TRIGGER IF NOT EXISTS receipts_once BEFORE UPDATE ON receipts WHEN OLD.consumed IS NOT NULL BEGIN SELECT RAISE(ABORT,'receipt reused'); END;
